"""Oddities in OPM's employment file, found by comparing it with the previous month's first report.

The employment file has one row per employee (`count` is 1 on every row, checked) and no person identifier. Four things
have gone wrong in OPM's files before, and each is checked here against the previous month's file, never against a
fixed standard, so a feature of OPM's coding that is always there (TSA rows that look alike, a "no data" label) stays
quiet:

* invalid: a column whose value is OPM's own word INVALID on many more rows than last month (a code OPM could not map);
* invalid_units: the same, for the unit (agency sub-element) a row belongs to, shown by agency;
* vocab: a label in a column that had many rows last month and is gone, or a new label with many rows (OPM renamed or
  re-grouped a category, so counts by that column do not compare across the two months);
* swings: a unit (agency code + sub-element code) whose row count moved a lot, said to look like a recoding when other
  units in the same agency moved the other way by a similar amount (people did not leave: they were relabelled);
* dups: a unit where the share of rows identical to another row in the same file jumped (the June 2026 Defense case).

profile() reads one file once and returns a small dict; compare() takes two profiles and returns the facts. Thresholds
are in config/opm.yaml (quirks:), with how they were chosen. Nothing here is estimated or modelled: every number is a
count of rows in the files.
"""
from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import yaml

CONFIG = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "opm.yaml").read_text(encoding="utf-8"))
Q = CONFIG["quirks"]
TOP = 3
LABELS = 4   # labels named per column in a vocab finding
SKIP_VALUES = {"snapshot_yyyymm"}   # a column that changes every month by design
UNIT_COLUMNS = {"agency_subelement", "agency_subelement_code"}   # new or renamed units are the swings and invalid_units checks


def profile(table: pa.Table) -> dict:
    """One pass over an employment file: row count, rows that say INVALID per column, how many rows carry each label
    in the columns with few labels, and per unit the rows and the distinct rows (rows minus distinct = rows identical to
    another row of the file). Every column is read as text."""
    n = table.num_rows
    if "count" in table.column_names:
        s = int(pc.sum(pc.cast(table["count"], pa.int64())).as_py() or 0)
        if s != n:
            raise ValueError(f"count column sums to {s} but the file has {n} rows")
    invalid, values = {}, {}
    for c in table.column_names:
        col = table[c]
        if not (pa.types.is_string(col.type) or pa.types.is_large_string(col.type)):
            col = pc.cast(col, pa.string())
        k = pc.sum(pc.fill_null(pc.equal(pc.utf8_upper(pc.utf8_trim_whitespace(col)), "INVALID"), False)).as_py() or 0
        if k:
            invalid[c] = int(k)
        if c in SKIP_VALUES or pc.count_distinct(col, mode="all").as_py() > Q["max_labels"]:
            continue
        values[c] = {("" if v["values"] is None else v["values"]): int(v["counts"]) for v in pc.value_counts(col).to_pylist()}
    keys = ["agency_code", "agency_subelement_code"]
    units = table.group_by(keys).aggregate([("agency", "min"), ("agency_subelement", "min"), ([], "count_all")])
    distinct = table.group_by(table.column_names).aggregate([([], "count_all")]).group_by(keys).aggregate([([], "count_all")])
    d = {(r["agency_code"], r["agency_subelement_code"]): r["count_all"] for r in distinct.to_pylist()}
    out = [{"agency_code": r["agency_code"], "unit_code": r["agency_subelement_code"], "agency": r["agency_min"],
            "unit": r["agency_subelement_min"], "n": r["count_all"],
            "distinct": d[(r["agency_code"], r["agency_subelement_code"])]} for r in units.to_pylist()]
    return {"rows": n, "invalid": invalid, "values": values, "units": out}


def _same_name_twin(col: str, cols) -> bool:
    return col.endswith("_code") and col[: -len("_code")] in cols


def _invalid(cur: dict, prev: dict) -> list[dict]:
    out = []
    for c, k in cur["invalid"].items():
        if c in ("agency_subelement", "agency_subelement_code") or _same_name_twin(c, cur["invalid"]):
            continue                      # units are reported by invalid_units, codes by their names
        before = prev["invalid"].get(c, 0)
        if k - before >= Q["invalid_min_rise"]:
            out.append({"column": c, "n": k, "prev_n": before, "share": k / cur["rows"],
                        "prev_share": before / prev["rows"]})
    return sorted(out, key=lambda x: (-(x["n"] - x["prev_n"]), x["column"]))


def _invalid_units(cur: dict, prev: dict) -> list[dict]:
    before = {(u["agency_code"], u["unit_code"]): u["n"] for u in prev["units"]}
    out = [{"agency_code": u["agency_code"], "agency": u["agency"], "unit_code": u["unit_code"], "n": u["n"],
            "prev_n": before.get((u["agency_code"], u["unit_code"]), 0)}
           for u in cur["units"] if str(u["unit"]).strip().upper() == "INVALID"]
    out = [u for u in out if u["n"] - u["prev_n"] >= Q["invalid_unit_min_rise"]]
    return sorted(out, key=lambda x: (-x["n"], x["agency_code"], x["unit_code"]))


def _vocab(cur: dict, prev: dict) -> list[dict]:
    out = []
    real = lambda v: v.strip() != "" and v.strip().upper() != "INVALID"   # noqa: E731  (blank is not a label; INVALID has its own check)
    for c, now in cur["values"].items():
        was = prev["values"].get(c)
        if was is None or c in UNIT_COLUMNS or c in Q["vocab_skip_columns"] or _same_name_twin(c, cur["values"]):
            continue
        gone = sorted(((v, k) for v, k in was.items() if v not in now and real(v) and k >= Q["vocab_min_rows"]), key=lambda x: (-x[1], x[0]))
        new = sorted(((v, k) for v, k in now.items() if v not in was and real(v) and k >= Q["vocab_min_rows"]), key=lambda x: (-x[1], x[0]))
        if gone or new:
            out.append({"column": c, "gone": [{"label": v, "n": k} for v, k in gone[:LABELS]], "n_gone": len(gone),
                        "gone_rows": sum(k for _, k in gone),
                        "new": [{"label": v, "n": k} for v, k in new[:LABELS]], "n_new": len(new),
                        "new_rows": sum(k for _, k in new),
                        "rows_affected": sum(k for _, k in gone) + sum(k for _, k in new)})
    return sorted(out, key=lambda x: (-x["rows_affected"], x["column"]))


def _swings(cur: dict, prev: dict) -> list[dict]:
    """Units that moved a lot, grouped for the email: all the units of one agency that moved and were offset by units
    moving the other way come as one group (recoded: True); a unit with no such offset is a group of its own."""
    key = lambda u: (u["agency_code"], u["unit_code"])   # noqa: E731  (never group by name: units share names)
    now, was = {key(u): u for u in cur["units"]}, {key(u): u for u in prev["units"]}
    diff = {k: now.get(k, {"n": 0})["n"] - was.get(k, {"n": 0})["n"] for k in set(now) | set(was)}
    moved = []
    for k, d in diff.items():
        u = now.get(k) or was[k]
        before = was.get(k, {"n": 0})["n"]
        if str(u["unit"]).strip().upper() == "INVALID" or k in {tuple(x) for x in Q["swing_skip_units"]}:
            continue                      # an INVALID unit is reported by invalid_units
        if abs(d) < Q["swing_min_rows"] or abs(d) < Q["swing_min_share"] * max(before, 1):
            continue
        offset = sum(abs(v) for kk, v in diff.items() if kk[0] == k[0] and kk != k and v * d < 0)
        moved.append({"agency_code": k[0], "agency": u["agency"], "unit_code": k[1], "unit": u["unit"],
                      "n": now.get(k, {"n": 0})["n"], "prev": before, "diff": d, "offset": int(offset),
                      "recoded": offset >= Q["recode_share"] * abs(d)})
    groups = []
    for ac in sorted({m["agency_code"] for m in moved if m["recoded"]}):
        units = sorted((m for m in moved if m["agency_code"] == ac and m["recoded"]), key=lambda m: (-abs(m["diff"]), m["unit_code"]))
        groups.append({"agency_code": ac, "agency": units[0]["agency"], "recoded": True, "n_units": len(units),
                       "units": units[:TOP], "size": sum(abs(m["diff"]) for m in units)})
    for m in moved:
        if not m["recoded"]:
            groups.append({"agency_code": m["agency_code"], "agency": m["agency"], "recoded": False, "n_units": 1,
                           "units": [m], "size": abs(m["diff"])})
    return sorted(groups, key=lambda g: (-g["size"], g["agency_code"], g["units"][0]["unit_code"]))


def _dups(cur: dict, prev: dict) -> list[dict]:
    was = {(u["agency_code"], u["unit_code"]): u for u in prev["units"]}
    out = []
    for u in cur["units"]:
        if u["n"] < Q["dup_min_rows"]:
            continue
        share = (u["n"] - u["distinct"]) / u["n"]
        p = was.get((u["agency_code"], u["unit_code"]))
        pshare = (p["n"] - p["distinct"]) / p["n"] if p and p["n"] else 0.0
        if share >= Q["dup_min_share"] and share - pshare >= Q["dup_min_jump"]:
            out.append({"agency_code": u["agency_code"], "agency": u["agency"], "unit_code": u["unit_code"], "unit": u["unit"],
                        "n": u["n"], "dups": u["n"] - u["distinct"], "share": share, "prev_share": pshare})
    return sorted(out, key=lambda x: (-x["share"], x["agency_code"], x["unit_code"]))


def compare(cur: dict, prev: dict) -> dict:
    """The oddities in this month's employment profile against the previous month's, each list longest-first."""
    return {"rows": cur["rows"], "prev_rows": prev["rows"],
            "invalid": _invalid(cur, prev), "invalid_units": _invalid_units(cur, prev), "vocab": _vocab(cur, prev),
            "swings": _swings(cur, prev), "dups": _dups(cur, prev)}


def any_found(q: dict | None) -> bool:
    return bool(q) and any(q.get(k) for k in ("invalid", "invalid_units", "vocab", "swings", "dups"))
