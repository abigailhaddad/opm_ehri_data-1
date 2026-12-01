"""The subject (2026-11-30): the tag and a short version of the code-written lead, no date or month (the owner: no
"week of November 23–29, 2026" in any subject), at most render.SUBJECT_MAX_CHARS characters, and only the lead's
own number."""
import copy
import json
import re
from pathlib import Path

import pytest

from opm_digest import render
from opm_digest.facts import TEXT

FIX = Path(__file__).resolve().parent / "fixtures"
MONTHS = ("January February March April May June July August September October November December "
          "Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec").split()


def real():
    return json.loads((FIX / "opm_202609_facts.json").read_text())


def no_date(s):
    return not re.search(r"\b(?:%s)\b|\b(?:19|20)\d\d\b|week of" % "|".join(MONTHS), s, re.I)


def numbers(s):
    return re.findall(r"\d[\d,.]*\d|\d", s)


def ok(s, f):
    return (s.startswith(TEXT["tag"] + ": ") and no_date(s) and len(s) <= render.SUBJECT_MAX_CHARS
            and all(x in render.lead(f) for x in numbers(s)))


def test_the_september_edition():
    f = real()
    s = render.subject(f)
    assert s == "EHRI data releases: deferred resignations up 1,096" and ok(s, f)


def lead_on(f, key):
    """f with every other lead candidate flattened, so `key` leads."""
    f = copy.deepcopy(f)
    f["accessions"]["prev_in_month"] = f["accessions"]["in_month"]
    f["separations"]["prev_in_month"] = f["separations"]["in_month"]
    f["drp"]["prev_total"] = f["drp"]["total"]
    f["rif"]["prev_total"] = f["rif"]["total"]
    for side in ("accessions_up", "separations_up"):
        for x in f["agencies"][side]:
            if not key.startswith({"accessions_up": "rise_hires", "separations_up": "rise_departures"}[side]):
                x["prev"] = x["n"]
    return f


@pytest.mark.parametrize("agency, want", [
    ("Department of Treasury", "EHRI data releases: departures at the Treasury Department up 1,073"),
    ("Department of Homeland Security", "EHRI data releases: Homeland Security Department departures up 1,073"),
    ("Department of the Interior", "EHRI data releases: departures at the Interior Department up 1,073"),
    ("Department of Health and Human Services", "EHRI data releases: Health and Human Services departures up 1,073"),
    ("Court Services and Offender Supervision Agency for the District of Columbia", None),
])
def test_agency_lead_fits_and_keeps_the_number(agency, want):
    f = lead_on(real(), "rise_departures")
    f["agencies"]["separations_up"][0]["agency"] = agency
    f["agencies"]["separations_up"] = f["agencies"]["separations_up"][:1]
    assert render._lead_pick(f)[0] == "rise_departures0"
    s = render.subject(f)
    assert ok(s, f), s
    if want:
        assert s == want
    else:
        assert s.endswith("… departures up 1,073") and s.split("…")[0].split()[-1].lower() not in render._DANGLING


def test_hires_lead():
    f = lead_on(real(), "rise_hires")
    f["agencies"]["accessions_up"] = f["agencies"]["accessions_up"][:1]
    s = render.subject(f)
    assert ok(s, f) and s.endswith("Treasury Department up 516"), s


@pytest.mark.parametrize("comparable", [False, True])
def test_no_lead_is_the_tag_and_no_date(comparable):
    f = real()
    f["comparable"] = comparable
    if comparable:
        f = lead_on(f, "none")
    assert render._lead_pick(f)[0] is None
    s = render.subject(f)
    assert s == "EHRI data releases: OPM's new workforce data is out" and no_date(s)
