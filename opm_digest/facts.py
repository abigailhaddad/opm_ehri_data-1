"""Every number in the email, computed with pandas from OPM's files. Nothing here is estimated or modelled.

Units: one row of an accessions or separations file is one personnel action (the `count` column is 1 on every row;
summing it is checked against the row count). An accessions row is someone joining an agency (a new hire or a
transfer in); a separations row is someone leaving (quit, retirement, transfer out, reduction in force...).

A month's file holds the actions OPM received for that month, including actions that took effect in earlier months
and were reported late. So "the September file" is not the same as "September's hires": both numbers are kept, and
every comparison is between two files at the same stage (each month's first report, v1).

Agencies are grouped by OPM's agency code, never by name (names are shown as OPM spells them, with a few
abbreviations written out). Sub-agencies are grouped by sub-element code within the agency code.
"""
from __future__ import annotations

import re

import pandas as pd

TECH_SERIES = {"2210": "IT management (2210)", "1550": "computer science (1550)", "1560": "data science (1560)"}
RARE_LOOKBACK = 24        # months of files a series must be absent from to count as "first hire in N months"
RARE_MIN_LOOKBACK = 12    # fewer months of history on the mirror than this: no rare-series fact
REPEAT_NOTE_SHARE = 0.02  # repeated rows are mentioned when at least this share of a file's rows repeat
TOP = 3

SEPARATION_LABELS = {   # OPM's separation_category -> plain words (unknown categories keep OPM's label)
    "QUIT": "quit",
    "RETIREMENT - VOLUNTARY": "voluntary retirement",
    "RETIREMENT - EARLY OUT": "early-out retirement",
    "RETIREMENT - OTHER": "other retirement",
    "TERMINATION (EXPIRED APPT/OTHER)": "termination (expired appointment or other)",
    "TRANSFER OUT - INDIVIDUAL TRANSFER": "transfer to another agency",
    "TRANSFER OUT - MASS TRANSFER": "mass transfer out",
    "REDUCTION IN FORCE (RIF)": "reduction in force",
    "OTHER SEPARATION": "other separation",
}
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
    """Series with at least one accession in this file and none in any of the previous months' files."""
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
            history: dict[str, set[str]] | None = None,
            prev2_acc: pd.DataFrame | None = None, prev2_sep: pd.DataFrame | None = None) -> dict:
    """All facts for one release. prev_* are the previous month's first-report files (None when there isn't a fair
    comparison); prev2_* the month before that's, used only to find the previous file's own repeated rows;
    history maps each earlier month to the set of series codes in its accessions file.

    Repeated rows: a row identical in every column to a row in the previous month's file is most likely the same
    action listed again, so it is left out of every count and comparison except the file totals ("total",
    "prev_total" of accessions and separations) and headcount. Both sides of a comparison are treated alike: this
    month's file without its repeats of last month's, last month's without its repeats of the month before. When
    the month before isn't on the mirror, last month's repeats can't be found, so nothing is left out on either
    side (f["repeats_excluded"] is False). The files have no person identifier, so a repeat can also be two real
    actions that look alike; leaving it out can undercount."""
    names = agency_names(acc, sep, prev_acc, prev_sep)
    f: dict = {"month": month, "prev_month": prev_month}
    comparable = prev_acc is not None and prev_sep is not None
    f["comparable"] = comparable
    excluded = comparable and prev2_acc is not None and prev2_sep is not None
    f["repeats_excluded"] = excluded
    full_acc, full_sep = acc, sep
    if excluded:
        rep_acc, rep_sep = repeated_rows(acc, prev_acc), repeated_rows(sep, prev_sep)
        acc, sep = acc[~rep_acc.to_numpy()], sep[~rep_sep.to_numpy()]
        full_prev_acc, full_prev_sep = prev_acc, prev_sep
        prev_acc = prev_acc[~repeated_rows(prev_acc, prev2_acc).to_numpy()]
        prev_sep = prev_sep[~repeated_rows(prev_sep, prev2_sep).to_numpy()]
        f["prev_repeats"] = {"accessions": len(full_prev_acc) - len(prev_acc), "separations": len(full_prev_sep) - len(prev_sep)}
    f["accessions"] = {"total": n_rows(full_acc), "in_month": in_month(acc, month)}
    f["separations"] = {"total": n_rows(full_sep), "in_month": in_month(sep, month)}
    for k in ("accessions", "separations"):
        f[k]["earlier"] = f[k]["total"] - f[k]["in_month"]
    if comparable:
        for k, df, full in (("accessions", prev_acc, full_prev_acc if excluded else prev_acc),
                            ("separations", prev_sep, full_prev_sep if excluded else prev_sep)):
            f[k]["prev_total"] = n_rows(full)
            f[k]["prev_in_month"] = in_month(df, prev_month)

    cats = sep["separation_category"].value_counts()
    f["separation_types"] = [{"category": c, "label": SEPARATION_LABELS.get(c, label(c).lower()), "n": int(v)}
                             for c, v in cats.items()]
    if "drp_indicator" in sep.columns:
        drp = sep[sep["drp_indicator"] == "Y"]
        f["drp"] = {"total": len(drp), "in_month": in_month(drp, month), "top": _top(by_agency(drp), names, 2)}
        if excluded:
            f["drp"]["repeated"] = int((full_sep["drp_indicator"] == "Y").sum()) - len(drp)
        if comparable and "drp_indicator" in prev_sep.columns:
            f["drp"]["prev_total"] = int((prev_sep["drp_indicator"] == "Y").sum())
    rif = sep[sep["separation_category"] == "REDUCTION IN FORCE (RIF)"]
    f["rif"] = {"total": len(rif)}
    if excluded:
        frif = full_sep[full_sep["separation_category"] == "REDUCTION IN FORCE (RIF)"]
        rr = frif[repeated_rows(frif, full_prev_sep).to_numpy()]
        f["rif"]["repeated"] = len(rr)
        if len(rr):
            g = rr.groupby("agency_code").size().sort_values(ascending=False, kind="stable")
            f["rif"]["repeated_top"] = {"agency": names.get(g.index[0], g.index[0]), "n": int(g.iloc[0])}
    if len(rif):
        g = rif.groupby(["agency_code", "agency_subelement_code"]).size().sort_values(ascending=False, kind="stable")
        (ac, sc), n = g.index[0], int(g.iloc[0])
        rows = rif[(rif["agency_code"] == ac) & (rif["agency_subelement_code"] == sc)]
        top = {"agency": names.get(ac, ac), "subelement": label(rows["agency_subelement"].iloc[0]), "n": n,
               "effective": sorted(set(rows["personnel_action_effective_date_yyyymm"]))}
        if comparable and not excluded:
            top["repeated_from_prev"] = int(repeated_rows(rows, prev_sep).sum())
        f["rif"]["largest"] = top
    if comparable and (len(rif) or excluded):   # with repeats left out, a month can have none new but some before
        f["rif"]["prev_total"] = int((prev_sep["separation_category"] == "REDUCTION IN FORCE (RIF)").sum())

    ha, hs = by_agency(acc), by_agency(sep)
    f["agencies"] = {"most_accessions": _top(ha, names), "most_separations": _top(hs, names)}
    if comparable:
        f["agencies"]["accessions_up"] = _changes(ha, by_agency(prev_acc), names)
        f["agencies"]["separations_up"] = _changes(hs, by_agency(prev_sep), names)
        f["agencies"]["prev_most_accessions"] = _top(by_agency(prev_acc), names, 1)
        f["agencies"]["prev_most_separations"] = _top(by_agency(prev_sep), names, 1)
        pc = prev_sep["separation_category"].value_counts()
        f["prev_top_separation_type"] = SEPARATION_LABELS.get(pc.index[0], label(pc.index[0]).lower()) if len(pc) else None
        f["repeats"] = ({"accessions": len(full_acc) - len(acc), "separations": len(full_sep) - len(sep)} if excluded else
                        {"accessions": int(repeated_rows(acc, prev_acc).sum()),
                         "separations": int(repeated_rows(sep, prev_sep).sum())})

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
    if emp is not None:
        f["employment"] = {"total": emp}
        if prev_emp is not None:
            f["employment"]["prev_total"] = prev_emp
            f["employment"]["diff"] = emp - prev_emp
    return f


def repeats_notable(f: dict) -> bool:
    r = f.get("repeats") or {}
    return any(r.get(k, 0) >= REPEAT_NOTE_SHARE * f[k]["total"] for k in ("accessions", "separations"))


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
