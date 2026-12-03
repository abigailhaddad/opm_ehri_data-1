"""The data quirks section: oddities in OPM's employment file against the previous month's. Small synthetic files, with
the thresholds shrunk to match; the real thresholds are in config/opm.yaml and were set from the mirror's history."""
import pyarrow as pa
import pytest

from opm_digest import quirks, render

SMALL = {"invalid_min_rise": 5, "invalid_unit_min_rise": 5, "vocab_min_rows": 5, "swing_min_rows": 10,
         "swing_min_share": 0.25, "recode_share": 0.5, "dup_min_rows": 10, "dup_min_share": 0.25, "dup_min_jump": 0.15,
         "max_labels": 500, "vocab_skip_columns": [], "swing_skip_units": []}


@pytest.fixture(autouse=True)
def small_thresholds(monkeypatch):
    monkeypatch.setattr(quirks, "Q", SMALL)


def rows(agency, unit, k, name=None, appt="CAREER", tenure="TENURE GROUP 1 - CAREER", distinct=None):
    """k rows for one unit; distinct=d makes only d different rows (the rest copy them: a different pay figure each)."""
    d = k if distinct is None else distinct
    return [{"agency_code": agency, "agency": f"DEPARTMENT {agency}", "agency_subelement_code": unit,
             "agency_subelement": name or f"UNIT {unit}", "appointment_type": appt, "tenure": tenure,
             "annualized_adjusted_basic_pay": str(i % d), "count": "1"} for i in range(k)]


def prof(*parts):
    return quirks.profile(pa.Table.from_pylist([r for p in parts for r in p]))


def base(**kw):
    """Three units; kw (a new tenure label, say) applies to every row, as when OPM renames a category."""
    return [rows("AA", "AA01", 100, **kw), rows("AA", "AA02", 80, **kw), rows("BB", "BB01", 60, **kw)]


def test_a_month_like_the_last_finds_nothing():
    q = quirks.compare(prof(*base()), prof(*base()))
    assert not quirks.any_found(q)
    assert q["rows"] == q["prev_rows"] == 240


def test_profile_counts_what_the_checks_need():
    p = prof(rows("AA", "AA01", 10, distinct=4), rows("AA", "AA02", 5, appt="INVALID"))
    assert p["rows"] == 15 and p["invalid"] == {"appointment_type": 5}
    assert p["values"]["appointment_type"] == {"CAREER": 10, "INVALID": 5}
    u = {x["unit_code"]: x for x in p["units"]}
    assert (u["AA01"]["n"], u["AA01"]["distinct"]) == (10, 4) and (u["AA02"]["n"], u["AA02"]["distinct"]) == (5, 5)


def test_count_column_must_match_rows():
    t = pa.Table.from_pylist([{"agency_code": "AA", "agency_subelement_code": "AA01", "agency": "A",
                               "agency_subelement": "U", "count": "2"}])
    with pytest.raises(ValueError, match="count column"):
        quirks.profile(t)


def test_invalid_values_that_grew_are_found_and_a_steady_count_is_not():
    prev = prof(rows("AA", "AA01", 100, appt="INVALID"))      # always INVALID: not news
    assert not quirks.compare(prof(rows("AA", "AA01", 100, appt="INVALID")), prev)["invalid"]
    cur = prof(rows("AA", "AA01", 80), rows("AA", "AA01", 20, appt="INVALID"))
    prev = prof(rows("AA", "AA01", 98), rows("AA", "AA01", 2, appt="INVALID"))
    [x] = quirks.compare(cur, prev)["invalid"]
    assert (x["column"], x["n"], x["prev_n"]) == ("appointment_type", 20, 2) and x["share"] == 0.2


def test_an_invalid_unit_is_found_by_code_and_reported_once():
    cur = prof(*base(), rows("AA", "AA**", 30, name="INVALID"))
    q = quirks.compare(cur, prof(*base()))
    assert [(u["agency_code"], u["unit_code"], u["n"]) for u in q["invalid_units"]] == [("AA", "AA**", 30)]
    assert not q["swings"]            # the INVALID unit is not also a "large change in one unit"


def test_a_renamed_label_is_found_and_the_code_twin_is_not_repeated():
    cur = prof(*base(tenure="SUBGROUP 1. COMPETITIVE SERVICE - CAREER"))
    q = quirks.compare(cur, prof(*base()))
    [v] = q["vocab"]
    assert v["column"] == "tenure" and v["gone"][0]["label"].startswith("TENURE GROUP 1") and v["gone_rows"] == 240
    assert v["new"][0]["label"].startswith("SUBGROUP 1") and v["new_rows"] == 240


def test_units_that_offset_each_other_look_like_a_recoding_and_a_lone_jump_does_not():
    prev = prof(rows("AA", "AA01", 100), rows("AA", "AA02", 100), rows("BB", "BB01", 100))
    cur = prof(rows("AA", "AA01", 40), rows("AA", "AA02", 160), rows("BB", "BB01", 100))     # 60 moved, AA only
    [g] = quirks.compare(cur, prev)["swings"]
    assert g["recoded"] and g["agency_code"] == "AA" and {u["unit_code"] for u in g["units"]} == {"AA01", "AA02"}
    cur = prof(rows("AA", "AA01", 100), rows("AA", "AA02", 100), rows("BB", "BB01", 160))   # BB grew, nothing offsets
    [g] = quirks.compare(cur, prev)["swings"]
    assert not g["recoded"] and g["units"][0]["unit_code"] == "BB01" and g["units"][0]["diff"] == 60


def test_swings_use_codes_never_names():
    """Two agencies each have an 'Office of the Secretary': a drop in one is not offset by a rise in the other."""
    name = "OFFICE OF THE SECRETARY"
    prev = prof(rows("AA", "AA01", 100, name=name), rows("BB", "BB01", 100, name=name))
    cur = prof(rows("AA", "AA01", 40, name=name), rows("BB", "BB01", 160, name=name))
    groups = quirks.compare(cur, prev)["swings"]
    assert len(groups) == 2 and not any(g["recoded"] for g in groups)


def test_a_jump_in_repeated_rows_is_found_and_a_steady_share_is_not():
    prev = prof(rows("AA", "AA01", 100, distinct=50), rows("AA", "AA02", 100))       # 50% repeats, both months
    assert not quirks.compare(prof(rows("AA", "AA01", 100, distinct=50), rows("AA", "AA02", 100)), prev)["dups"]
    cur = prof(rows("AA", "AA01", 100, distinct=50), rows("AA", "AA02", 100, distinct=40))
    [d] = quirks.compare(cur, prev)["dups"]
    assert d["unit_code"] == "AA02" and d["share"] == 0.6 and d["prev_share"] == 0.0


# ── what the email prints ───────────────────────────────────────────────────────

def facts_with(q):
    return {"month": "202610", "prev_month": "202609", "quirks": q}


def test_no_quirks_no_section_and_no_bullets():
    assert render.quirk_bullets({"month": "202610", "prev_month": "202609"}) == []
    assert render.quirk_bullets(facts_with(quirks.compare(prof(*base()), prof(*base())))) == []


def test_the_bullets_say_what_changed_in_words():
    prev = prof(rows("AA", "AA01", 100), rows("AA", "AA02", 100))
    new = "SUBGROUP 1. X - Y"
    cur = prof(rows("AA", "AA01", 20, appt="INVALID", tenure=new), rows("AA", "AA01", 20, tenure=new),
               rows("AA", "AA02", 160, tenure=new), rows("AA", "AA**", 30, name="INVALID", tenure=new))
    text = "\n".join(render.quirk_bullets(facts_with(quirks.compare(cur, prev))))
    assert "**INVALID values:**" in text and "appointment type (20 rows" in text
    assert "**An INVALID unit:** 30 rows at the Department Aa belong to a unit OPM calls INVALID (`AA**`)" in text
    assert "**Labels changed:**" in text and "Tenure Group 1" in text and "Subgroup 1" in text
    assert "**Units that moved around within" in text and "A new label" not in text   # INVALID and units have their own checks
    assert "—" not in text and "  " not in text


def test_a_long_list_is_cut_and_counted():
    q = {"rows": 1, "prev_rows": 1, "invalid": [], "invalid_units": [], "vocab": [], "dups": [],
         "swings": [{"agency_code": f"A{i}", "agency": f"DEPARTMENT OF A{i}", "recoded": False, "n_units": 1, "size": 9 - i,
                     "units": [{"unit": f"U{i}", "unit_code": f"U{i}", "diff": 9 - i, "prev": 1, "n": 10 - i}]} for i in range(5)]}
    out = render.quirk_bullets(facts_with(q))
    assert len(out) == render.SHOW + 1 and out[-1] == "And 2 more things that look off."


def test_october_2026_as_found_in_opm_files():
    """quirks.compare() of OPM's October 2026 employment file (first report) against September's, as found on
    2026-12-03 (tests/fixtures/opm_202610_quirks.json): the appointment type and tenure INVALIDs, the tenure labels
    that went away, the new INVALID Army unit and the Army units that offset each other."""
    import json
    from pathlib import Path
    q = json.loads((Path(__file__).parent / "fixtures" / "opm_202610_quirks.json").read_text())
    assert (q["rows"], q["prev_rows"]) == (2020602, 2017021)
    assert [x["column"] for x in q["invalid"]][:2] == ["appointment_type", "tenure"]
    assert [(u["unit_code"], u["n"]) for u in q["invalid_units"]] == [("AR**", 1054)]
    assert q["vocab"][0]["column"] == "tenure" and q["vocab"][0]["gone_rows"] == 1358912
    [g] = q["swings"]
    assert g["recoded"] and {u["unit_code"] for u in g["units"]} == {"ARXC", "ARXQ", "ARAP"} and not q["dups"]
    text = "\n".join(render.quirk_bullets(facts_with(q)))
    assert "appointment type (66,976 rows, 3.3%, up from 28,344)" in text
    assert "no longer uses Tenure Group 1, Tenure Group 2, Tenure Group 3 and No Tenure Group" in text
    assert "1,054 rows at the Army belong to a unit OPM calls INVALID (`AR**`)" in text
    assert "Units that moved around within the Army" in text


def test_the_exclusions_chosen_from_the_history(monkeypatch):
    """Free-text union names, blank labels, a code beside its name and the DoD schools stay quiet; a real rename of
    a category and a real swing at another unit do not."""
    monkeypatch.setattr(quirks, "Q", {**SMALL, "vocab_skip_columns": ["bargaining_unit"], "swing_skip_units": [["AA", "AA01"]]})

    def with_cols(kw, unit_rows):
        return [{**r, **kw} for r in unit_rows]
    prev = prof(with_cols({"bargaining_unit": "LOCAL 1", "pay_plan": "", "pay_plan_code": "", "grade_code": "1"}, rows("AA", "AA01", 100)))
    cur = prof(with_cols({"bargaining_unit": "LOCAL 2", "pay_plan": "GS", "pay_plan_code": "G", "grade_code": "2"}, rows("AA", "AA01", 40)))
    q = quirks.compare(cur, prev)
    assert not q["vocab"] or all(v["column"] not in ("bargaining_unit", "pay_plan_code") for v in q["vocab"])
    by = {v["column"]: v for v in q["vocab"]}
    assert set(by) == {"grade_code", "pay_plan"}                   # pay_plan_code is skipped: its name column says it
    assert by["pay_plan"]["gone"] == [] and by["pay_plan"]["new"][0]["label"] == "GS"   # a blank is not a label that went away
    assert not q["swings"]                                         # AA01's drop of 60 rows is in swing_skip_units
