"""Every number in the email, computed with pandas from OPM's files. Nothing here is estimated or modelled.

Units: one row of an accessions or separations file is one personnel action (the `count` column is 1 on every row;
summing it is checked against the row count). An accessions row is someone joining an agency (a new hire or a
transfer in); a separations row is someone leaving (quit, retirement, transfer out, reduction in force...).

Hires and departures leave out transfers between agencies (TRANSFER_IN, TRANSFER_OUT below): a transfer moves a
federal employee from one agency to another, so it is neither a hire into nor a departure from federal service. Every
hire and departure count uses them (totals, in-month counts, agencies, departure types, tech series, rare series).
Deferred resignations, reductions in force and the repeated-rows check use every row of the file. OPM's own "new
hire" categories still include some moves between agencies (from an excepted-service job, or into a different type
of service), so hires are not all people new to federal service.

A month's file holds the actions OPM received for that month, including actions that took effect in earlier months
and were reported late. So "the September file" is not the same as "September's hires": both numbers are kept, and
every comparison is between two files at the same stage (each month's first report, v1).

Agencies are grouped by OPM's agency code, never by name (names are shown as OPM spells them, with a few
abbreviations written out). Sub-agencies are grouped by sub-element code within the agency code.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import yaml

RARE_LOOKBACK = 24        # months of files a series must be absent from to count as "first hire in N months"
RARE_MIN_LOOKBACK = 12    # fewer months of history on the mirror than this: no rare-series fact
# The repeat alarm's threshold: the share of a file's rows identical to rows in the previous month's file at which
# the email says it looks like a processing error and the run opens an issue. Set from the history of every month
# pair on the mirror; see config/opm.yaml.
CONFIG = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "opm.yaml").read_text(encoding="utf-8"))
REPEAT_ALARM_SHARE = float(CONFIG["repeat_alarm_share"])
TEXT = CONFIG["text"]   # every word of the email: config/opm.yaml text:
TECH_SERIES = {code: f"{name} ({code})" for code, name in TEXT["tech_series"].items()}
TOP = 3

# OPM's accession_category_code / separation_category_code for a move between agencies "with a break in service of 3
# days or less" (FedScope Data Definitions, revised February 18, 2014, pp. 3-4 and 12-13: "Transfers-In" (a)
# Individual, (b) Mass; "Transfers-Out" (a) Individual, (b) Mass). data.opm.gov's files use the same codes and labels;
# checked 2026-12-01 on every month's earliest accessions and separations file on the mirror (Jan 2005 to Sep 2026):
# each code has had one label throughout, and no other code is labelled a transfer. transfers() fails if that changes.
TRANSFER_IN = {"AA": "TRANSFER IN - INDIVIDUAL TRANSFER", "AB": "TRANSFER IN - MASS TRANSFER"}
TRANSFER_OUT = {"SA": "TRANSFER OUT - INDIVIDUAL TRANSFER", "SB": "TRANSFER OUT - MASS TRANSFER"}

# OPM's separation_category -> plain words (unknown categories keep OPM's label); config/opm.yaml text:
SEPARATION_LABELS = {cat: words[0] for cat, words in TEXT["separation_types"].items()}
ABBREV = {"NAT": "National", "DEV": "Development", "CORP": "Corporation", "FED": "Federal", "ADMIN": "Administration",
          "COMM": "Commission", "DEPT": "Department", "INTL": "International", "SVC": "Service", "SVCS": "Services"}
_SMALL = {"of", "and", "the", "for", "in", "on", "to", "a", "an", "or", "at", "by"}
_KEEP_UPPER = {"U.S.", "IT", "RIF", "SES", "NASA", "FBI", "IRS", "VA", "DC"}


def label(s) -> str:
    """OPM's upper-case name, easier to read: 'NAT AERONAUTICS AND SPACE ADMINISTRATION' ->
    'National Aeronautics and Space Administration'. Words with periods or in parentheses stay as written."""
    out, depth = [], 0
    for i, w in enumerate(str(s).split()):
        depth += w.count("(")
        if depth > 0 or "." in w or w in _KEEP_UPPER:
            out.append(w)
        elif w in ABBREV:
            out.append(ABBREV[w])
        elif i > 0 and w.lower() in _SMALL:
            out.append(w.lower())
        else:
            out.append("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
        depth -= w.count(")")
    return " ".join(out)


def n_rows(df: pd.DataFrame) -> int:
    """Actions in a file: rows, checked against the sum of OPM's `count` column."""
    if "count" in df.columns:
        s = int(pd.to_numeric(df["count"], errors="raise").sum())
        if s != len(df):
            raise ValueError(f"count column sums to {s} but the file has {len(df)} rows")
    return len(df)


def transfers(df: pd.DataFrame, kind: str) -> pd.Series:
    """True for each row that is a transfer between agencies. kind: "accession" or "separation". Raises if a
    transfer code carries a different label, or a row labelled a transfer has another code (OPM changed its codes)."""
    codes = TRANSFER_IN if kind == "accession" else TRANSFER_OUT
    code = df[f"{kind}_category_code"].astype("string").str.strip()
    lab = df[f"{kind}_category"].astype("string").str.strip().str.upper()
    is_t = code.isin(list(codes)).fillna(False)
    bad = (is_t & (lab != code.map(codes))).fillna(True) | (~is_t & lab.str.startswith("TRANSFER").fillna(False))
    if bad.any():
        pairs = sorted(set(zip(code[bad].fillna("<NA>"), lab[bad].fillna("<NA>"))))
        raise ValueError(f"{kind} category codes don't match the transfer codes in facts.py: {pairs[:5]}")
    return is_t.astype(bool)


def in_month(df: pd.DataFrame, yyyymm: str) -> int:
    return int((df["personnel_action_effective_date_yyyymm"] == yyyymm).sum())


def agency_names(*dfs) -> dict[str, str]:
    """agency_code -> the name OPM uses most for it in these files."""
    both = pd.concat([d[["agency_code", "agency"]] for d in dfs if d is not None])
    return {c: label(g.value_counts().index[0]) for c, g in both.groupby("agency_code")["agency"]}


def by_agency(df: pd.DataFrame) -> pd.Series:
    return df.groupby("agency_code").size().sort_values(ascending=False, kind="stable")


def repeated_rows(cur: pd.DataFrame, prev: pd.DataFrame) -> pd.Series:
    """True for each row of `cur` identical in every shared column to some row of `prev`. The files carry no
    person identifier, so a match can be one action listed in both files or two actions that look alike."""
    cols = sorted(set(cur.columns) & set(prev.columns))
    h = lambda d: pd.util.hash_pandas_object(d[cols].astype("string").fillna("<NA>"), index=False)  # noqa: E731
    return pd.Series(h(cur).isin(set(h(prev))).to_numpy(), index=cur.index)


def _top(series: pd.Series, names: dict, n: int = TOP) -> list[dict]:
    return [{"agency": names.get(c, c), "agency_code": c, "n": int(v)} for c, v in series.head(n).items()]


def _changes(cur: pd.Series, prev: pd.Series, names: dict, n: int = 2) -> list[dict]:
    d = pd.concat([cur.rename("cur"), prev.rename("prev")], axis=1).fillna(0).astype(int)
    d["diff"] = d["cur"] - d["prev"]
    d = d.sort_values(["diff", "cur"], ascending=False, kind="stable")
    return [{"agency": names.get(c, c), "agency_code": c, "n": int(r["cur"]), "prev": int(r["prev"]), "diff": int(r["diff"])}
            for c, r in d.head(n).iterrows() if r["diff"] > 0]


def rare_series(acc: pd.DataFrame, history: dict[str, set[str]], names: dict) -> list[dict]:
    """Series with at least one hire in this file (acc: transfers already left out) and no accession at all, transfers
    included, in any of the previous months' files (history), so "first hire" holds either way."""
    if len(history) < RARE_MIN_LOOKBACK:
        return []
    seen = set().union(*history.values())
    codes = acc["occupational_series_code"].astype("string").str.strip()
    ok = codes.str.fullmatch(r"\d{4}").fillna(False) & ~codes.isin(seen)
    out = []
    for code, g in acc[ok.to_numpy()].groupby(codes[ok]):
        out.append({"series_code": code, "series": label(g["occupational_series"].iloc[0]), "n": len(g),
                    "agencies": sorted({names.get(c, c) for c in g["agency_code"]}),
                    "effective": sorted(set(g["personnel_action_effective_date_yyyymm"])),
                    "months_checked": len(history), "since": min(history)})
    return sorted(out, key=lambda x: (-x["n"], x["series_code"]))


def compute(month: str, acc: pd.DataFrame, sep: pd.DataFrame, prev_month: str,
            prev_acc: pd.DataFrame | None, prev_sep: pd.DataFrame | None,
            emp: int | None = None, prev_emp: int | None = None,
            history: dict[str, set[str]] | None = None, quirks: dict | None = None) -> dict:
    """All facts for one release. prev_* are the previous month's first-report files (None when there isn't a fair
    comparison); history maps each earlier month to the set of series codes in its accessions file; quirks is
    quirks.compare() of the two months' employment files (None when there is no fair comparison)."""
    names = agency_names(acc, sep, prev_acc, prev_sep)
    f: dict = {"month": month, "prev_month": prev_month}
    # every row of each file: the repeat check and the deferred-resignation and RIF counts use these
    all_acc, all_sep, all_prev_sep = acc, sep, prev_sep
    f["file_rows"] = {"accessions": n_rows(all_acc), "separations": n_rows(all_sep)}
    t_in, t_out = transfers(acc, "accession"), transfers(sep, "separation")
    f["transfers"] = {"in": int(t_in.sum()), "out": int(t_out.sum()),
                      "in_in_month": in_month(acc[t_in], month), "out_in_month": in_month(sep[t_out], month)}
    acc, sep = acc[~t_in], sep[~t_out]          # hires and departures from here on
    if prev_acc is not None and prev_sep is not None:
        f["file_rows"]["prev_accessions"], f["file_rows"]["prev_separations"] = n_rows(prev_acc), n_rows(prev_sep)
        p_in, p_out = transfers(prev_acc, "accession"), transfers(prev_sep, "separation")
        f["transfers"]["prev_in"], f["transfers"]["prev_out"] = int(p_in.sum()), int(p_out.sum())
        all_prev_acc = prev_acc
        prev_acc, prev_sep = prev_acc[~p_in], prev_sep[~p_out]
    f["accessions"] = {"total": len(acc), "in_month": in_month(acc, month)}
    f["separations"] = {"total": len(sep), "in_month": in_month(sep, month)}
    for k, df in (("accessions", acc), ("separations", sep)):
        f[k]["earlier"] = f[k]["total"] - f[k]["in_month"]
    comparable = prev_acc is not None and prev_sep is not None
    f["comparable"] = comparable
    if comparable:
        for k, df in (("accessions", prev_acc), ("separations", prev_sep)):
            f[k]["prev_total"] = len(df)
            f[k]["prev_in_month"] = in_month(df, prev_month)

    cats = sep["separation_category"].value_counts()
    f["separation_types"] = [{"category": c, "label": SEPARATION_LABELS.get(c, label(c).lower()), "n": int(v)}
                             for c, v in cats.items()]
    if "drp_indicator" in all_sep.columns:
        drp = all_sep[all_sep["drp_indicator"] == "Y"]
        f["drp"] = {"total": len(drp), "in_month": in_month(drp, month), "top": _top(by_agency(drp), names, 2)}
        if comparable and "drp_indicator" in all_prev_sep.columns:
            f["drp"]["prev_total"] = int((all_prev_sep["drp_indicator"] == "Y").sum())
    rif = all_sep[all_sep["separation_category"] == "REDUCTION IN FORCE (RIF)"]
    f["rif"] = {"total": len(rif)}
    if len(rif):
        g = rif.groupby(["agency_code", "agency_subelement_code"]).size().sort_values(ascending=False, kind="stable")
        (ac, sc), n = g.index[0], int(g.iloc[0])
        rows = rif[(rif["agency_code"] == ac) & (rif["agency_subelement_code"] == sc)]
        top = {"agency": names.get(ac, ac), "subelement": label(rows["agency_subelement"].iloc[0]), "n": n,
               "effective": sorted(set(rows["personnel_action_effective_date_yyyymm"]))}
        if comparable:
            top["repeated_from_prev"] = int(repeated_rows(rows, all_prev_sep).sum())
        f["rif"]["largest"] = top
        if comparable:
            f["rif"]["prev_total"] = int((all_prev_sep["separation_category"] == "REDUCTION IN FORCE (RIF)").sum())

    ha, hs = by_agency(acc), by_agency(sep)
    f["agencies"] = {"most_accessions": _top(ha, names), "most_separations": _top(hs, names)}
    if comparable:
        f["agencies"]["accessions_up"] = _changes(ha, by_agency(prev_acc), names)
        f["agencies"]["separations_up"] = _changes(hs, by_agency(prev_sep), names)
        f["agencies"]["prev_most_accessions"] = _top(by_agency(prev_acc), names, 1)
        f["agencies"]["prev_most_separations"] = _top(by_agency(prev_sep), names, 1)
        pc = prev_sep["separation_category"].value_counts()
        f["prev_top_separation_type"] = SEPARATION_LABELS.get(pc.index[0], label(pc.index[0]).lower()) if len(pc) else None
        f["repeats"] = {"accessions": int(repeated_rows(all_acc, all_prev_acc).sum()),
                        "separations": int(repeated_rows(all_sep, all_prev_sep).sum())}

    f["tech"] = []
    for code, name in TECH_SERIES.items():
        row = {"series_code": code, "series": name,
               "accessions": int((acc["occupational_series_code"] == code).sum()),
               "separations": int((sep["occupational_series_code"] == code).sum())}
        if comparable:
            row["prev_accessions"] = int((prev_acc["occupational_series_code"] == code).sum())
            row["prev_separations"] = int((prev_sep["occupational_series_code"] == code).sum())
        f["tech"].append(row)
    f["rare_series"] = rare_series(acc, history or {}, names)
    if quirks is not None:
        f["quirks"] = quirks
    if emp is not None:
        f["employment"] = {"total": emp}
        if prev_emp is not None:
            f["employment"]["prev_total"] = prev_emp
            f["employment"]["diff"] = emp - prev_emp
    return f


def repeats_alarm(f: dict) -> list[str]:
    """The files ("accessions", "separations") whose rows repeat the previous month's file at a processing-error
    scale (REPEAT_ALARM_SHARE or more of the file's rows, transfers included). Repeats are always counted; this only
    raises the alarm."""
    r = f.get("repeats") or {}
    rows = f.get("file_rows") or {k: f[k]["total"] for k in ("accessions", "separations")}
    return [k for k in ("accessions", "separations")
            if rows[k] and r.get(k, 0) >= REPEAT_ALARM_SHARE * rows[k]]


def numbers_in(f) -> set[str]:
    """Every number the facts hold, as digit strings (for checking prose)."""
    out: set[str] = set()

    def walk(o):
        if isinstance(o, bool):
            return
        if isinstance(o, int):
            out.add(str(abs(o)))
        elif isinstance(o, str):
            out.update(x.replace(",", "") for x in re.findall(r"\d[\d,]*", o))
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, (list, tuple, set)):
            for v in o:
                walk(v)
    walk(f)
    return out
