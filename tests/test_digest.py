"""EHRI data releases email: facts, rendering, the opening's checks, the send guards, posts and methods."""
import datetime as dt
import re
from pathlib import Path

import pandas as pd
import pytest
from topic_mail import checks, how_url, posts

from opm_digest import data, facts, methods, opening, render, run

ROOT = Path(__file__).resolve().parents[1]


# OPM's category codes and labels, as in every accessions and separations file on the mirror (2005-2026)
ACC_CODES = {"TRANSFER IN - INDIVIDUAL TRANSFER": "AA", "TRANSFER IN - MASS TRANSFER": "AB",
             "NEW HIRE - COMPETITIVE SERVICE APPOINTMENT": "AC", "NEW HIRE - EXCEPTED SERVICE APPOINTMENT": "AD",
             "NEW HIRE - SENIOR EXECUTIVE SERVICE (SES) APPT": "AE"}
SEP_CODES = {"TRANSFER OUT - INDIVIDUAL TRANSFER": "SA", "TRANSFER OUT - MASS TRANSFER": "SB", "QUIT": "SC",
             "RETIREMENT - VOLUNTARY": "SD", "RETIREMENT - EARLY OUT": "SE", "RETIREMENT - OTHER": "SG",
             "REDUCTION IN FORCE (RIF)": "SH", "TERMINATION (EXPIRED APPT/OTHER)": "SJ", "OTHER SEPARATION": "SL"}
NEW_HIRE = "NEW HIRE - COMPETITIVE SERVICE APPOINTMENT"


def acc_rows(rows, category=NEW_HIRE):
    """rows: (agency_code, agency, series_code, series, effective)"""
    return pd.DataFrame([{"agency_code": a, "agency": an, "agency_subelement": an, "agency_subelement_code": a + "00",
                          "occupational_series_code": sc, "occupational_series": sn,
                          "personnel_action_effective_date_yyyymm": e, "count": "1",
                          "accession_category": category, "accession_category_code": ACC_CODES[category]}
                         for a, an, sc, sn, e in rows])


def sep_rows(rows):
    """rows: (agency_code, agency, subelement, category, drp, effective, series_code)"""
    return pd.DataFrame([{"agency_code": a, "agency": an, "agency_subelement": sub, "agency_subelement_code": a + sub[:2],
                          "separation_category": cat, "separation_category_code": SEP_CODES[cat], "drp_indicator": drp,
                          "personnel_action_effective_date_yyyymm": e,
                          "occupational_series_code": sc, "occupational_series": "X", "count": "1"}
                         for a, an, sub, cat, drp, e, sc in rows])


VA, IN, ST = ("VA", "DEPARTMENT OF VETERANS AFFAIRS"), ("IN", "DEPARTMENT OF INTERIOR"), ("ST", "DEPARTMENT OF STATE")


def sample():
    acc = acc_rows([(*VA, "2210", "INFORMATION TECHNOLOGY MANAGEMENT", "202609")] * 5
                   + [(*IN, "0401", "BIOLOGY", "202608")] * 2 + [(*IN, "0993", "RAILROAD RETIREMENT CLAIMS", "202609")]
                   + [(*IN, " ", "NO DATA REPORTED", "202609")])
    rif = (*ST, "DEPARTMENT OF STATE", "REDUCTION IN FORCE (RIF)", "N", "202510", "0201")
    sep = sep_rows([(*VA, "VHA", "QUIT", "N", "202609", "0610")] * 4 + [(*IN, "NPS", "RETIREMENT - VOLUNTARY", "Y", "202609", "0025")] * 3
                   + [rif] * 2 + [(*VA, "VHA", "QUIT", "N", "202607", "1560")])
    pacc = acc_rows([(*VA, "2210", "INFORMATION TECHNOLOGY MANAGEMENT", "202608")] * 3 + [(*IN, "0401", "BIOLOGY", "202608")])
    psep = sep_rows([(*VA, "VHA", "QUIT", "N", "202608", "0610")] * 2 + [rif])
    history = {data.prev_month("202609", i): {"2210", "0401"} for i in range(1, 25)}
    return facts.compute("202609", acc, sep, "202608", pacc, psep, 100, 112, history)


def test_data_helpers():
    files = data.parse_files(["accessions/accessions_202609_v1.parquet", "separations/separations_202609_v1.parquet",
                              "accessions/accessions_202608_v2.parquet", "accessions/accessions_202608_v1.parquet",
                              "accessions/accessions_202610_v1.parquet", "README.md", "accessions/x_202601_v1.parquet"])
    assert files[("accessions", "202608")] == [1, 2]
    assert data.newest_release(files) == "202609"          # October has no separations file yet
    assert data.first(files, "accessions", "202608").endswith("_202608_v1.parquet")
    assert data.latest(files, "accessions", "202608").endswith("_202608_v2.parquet")
    assert data.first_report({("separations", "202503"): [3]}, "separations", "202503") is None
    assert data.prev_month("202601") == "202512" and data.prev_month("202609", 24) == "202409"
    assert data.edition("202609") == "2026-09-01" and data.month_label("202609") == "September 2026"


def test_label_and_article():
    assert facts.label("NAT AERONAUTICS AND SPACE ADMINISTRATION") == "National Aeronautics and Space Administration"
    assert facts.label("U.S. AGENCY FOR INTERNATIONAL DEV") == "U.S. Agency for International Development"
    assert facts.label("REDUCTION IN FORCE (RIF)") == "Reduction in Force (RIF)"
    assert render.the("Department of State") == "the State Department"            # ordinary names
    assert render.the("Department of Interior") == "the Interior Department"
    assert render.the("Department of the Treasury") == "the Treasury Department"
    assert render.the("Department of the Army") == "the Army"
    assert render.the("Department of Veterans Affairs") == "the Veterans Affairs Department"   # one style for all
    assert render.the("Department of Health and Human Services") == "the Health and Human Services Department"
    assert render.the("Social Security Administration") == "the Social Security Administration"


def test_count_column_must_match_rows():
    df = pd.DataFrame({"count": ["1", "2"]})
    with pytest.raises(ValueError, match="count column"):
        facts.n_rows(df)


def test_facts():
    f = sample()
    assert f["accessions"] == {"total": 9, "in_month": 7, "earlier": 2, "prev_total": 4, "prev_in_month": 4}
    assert f["separations"]["total"] == 10 and f["separations"]["in_month"] == 7 and f["separations"]["earlier"] == 3
    assert [(t["label"], t["n"]) for t in f["separation_types"]] == [("quit", 5), ("voluntary retirement", 3),
                                                                     ("reduction in force", 2)]
    assert f["drp"]["total"] == 3 and f["drp"]["top"][0]["agency"] == "Department of Interior" and f["drp"]["prev_total"] == 0
    assert f["rif"]["largest"] == {"agency": "Department of State", "subelement": "Department of State", "n": 2,
                                   "effective": ["202510"], "repeated_from_prev": 2}
    assert f["agencies"]["most_accessions"][0] == {"agency": "Department of Veterans Affairs", "agency_code": "VA", "n": 5}
    assert [x["agency"] for x in f["agencies"]["separations_up"]] == ["Department of Veterans Affairs",
                                                                     "Department of Interior"]   # tie: larger count first
    tech = {t["series_code"]: t for t in f["tech"]}
    assert tech["2210"]["accessions"] == 5 and tech["2210"]["prev_accessions"] == 3 and tech["1560"]["separations"] == 1
    # blank series codes never count as a rare series
    assert [r["series_code"] for r in f["rare_series"]] == ["0993"]
    assert f["employment"] == {"total": 100, "prev_total": 112, "diff": -12}
    assert f["repeats"]["separations"] >= 2


def test_rare_series_needs_enough_history():
    acc = acc_rows([(*VA, "0993", "X", "202609")])
    assert facts.rare_series(acc, {"202608": set()}, {}) == []


def test_body_short_caveat_only_when_unusual_and_one_footer_line():
    f = sample()
    f["file_versions"] = [1]
    f["repeats"] = {"accessions": 0, "separations": 0}   # the tiny sample's few repeats are a big share; not this test
    paths = {"accessions": "accessions/accessions_202609_v1.parquet",
             "separations": "separations/separations_202609_v1.parquet", "employment": None}
    b = render.body(f, paths, {"number": 100, "url": "https://github.com/Impact-Map/opm_ehri_data/issues/100"})
    assert b.startswith("OPM's September 2026 data is out, with no large changes from August.")
    assert "- **Hires:** 7 took effect in September, up 3 from August." in b
    assert "1 departure (+1)" in b
    assert "Most hires" not in b and "How people left" not in b     # standing facts only when they change
    assert "first-report numbers" not in b and "Comparisons are with" not in b   # standing caveats: methods page
    assert "The files:" not in b and "huggingface.co" not in b                   # data links: methods page
    assert not checks.footer_problems(b, how_url(methods.SLUG), methods.REPO, claude=False)   # one footer line, last
    assert "**Reductions in force:** 2, up 1 from August. Most were at the State Department (2)." in b   # every row counted
    assert "repeat" not in b
    assert "(2210)" not in b and "\n  - IT management:" in b                    # tech: one sub-line per series, no codes
    assert "- **Headcount:** 100 employees, down 12 from August." in b
    assert "Written" not in b and "Claude" not in b       # code-only version
    # one plain line on late reporting, words in config/opm.yaml, right under the bullets
    late = "Agencies report some actions late, so later OPM files will add to September's hires and departures."
    assert b.count("Hires and departures don't count transfers between agencies.") == 1
    assert late == render.late_line(f) and b.count(late) == 1 and len(re.findall(r"\blate\b", b)) == 1
    assert render.subject(f) == "EHRI data releases: OPM's new workforce data is out"   # no large change: no lead
    from opm_digest import facts as F
    f["repeats"] = {"accessions": 0, "separations": 0}
    assert render.unusual(f) is None
    f["repeats"] = {"accessions": f["accessions"]["total"], "separations": 0}       # the whole file repeats August's
    assert render.unusual(f) == ("OPM's September hires file repeats about 9 rows from August's, which looks like a "
                                 "processing error; counts include them.")
    assert render.unusual(f) in render.body(f, paths, None)
    f["repeats"] = {"accessions": 0, "separations": 0}
    f["file_versions"] = [3]
    assert render.unusual(f).startswith("These numbers come from a re-issue of OPM's September files")
    assert not checks.footer_problems(render.body(f, paths, None, {"lead": "L.", "bullets": ["**X:** y."]}),
                                      how_url(methods.SLUG), methods.REPO, claude=True)   # with the Claude opening


def ok_opening():
    return opening.Opening(
        lead="Quits led departures in OPM's September 2026 data, with 7 hires taking effect in September.",
        bullets=["**How people left:** quits came first (5), ahead of voluntary retirements.",
                 "**Agencies:** the Department of Veterans Affairs had the most hires (5).",
                 "**Deferred resignations:** 3 departures, all at the Department of Interior, up 3 from August's file.",
                 "**Headcount:** the September snapshot lists 100 employees, down from 112 in August."])


def test_a_good_opening_passes():
    assert opening.problems(ok_opening(), sample()) == []


@pytest.mark.parametrize("bad,expect", [
    ("**Agencies:** hires rose 12% at the Department of Veterans Affairs.", "percentage"),
    ("**Agencies:** the Department of Veterans Affairs hired 6 people.", "numbers not computed"),
    ("**Agencies:** 9 people were hired in September.", "file total described as September's own"),
    ("**Headcount:** headcount rose from 100 to 112.", "not a before/after pair"),
    ("**Headcount:** headcount rose to 112 from 100.", "not a before/after pair"),
    ("**Headcount:** up 12 from August's first snapshot.", "wrong direction"),
    ("**Agencies:** the Department of Energy hired 5 people.", "agency name not in the figures"),
    ("**Agencies:** a dramatic 5 hires at the Department of Veterans Affairs.", "judgment word"),
    ("**Agencies:** the final count is 5 at the Department of Veterans Affairs.", "contradicts the late-reporting"),
    ("**Agencies:** 5 hires, more than a year earlier.", "contradicts the late-reporting"),
    ("**Agencies:** you should watch the Department of Veterans Affairs (5).", "advice"),
    ("**Agencies:** Pentagon hiring held at 5.", "not in the figures: 'Pentagon'"),
    ("Agencies: 5 hires at the Department of Veterans Affairs.", "bold label"),
    ("**Pentagon hiring:** 5 hires at the Department of Veterans Affairs.", "name in a label not in the figures"),
    ("**Hiring at Energy:** 5 hires at the Department of Veterans Affairs.", "name in a label not in the figures"),
    ("**Agencies:** 5 hires at the Department of Veterans Affairs, as the facts show.", "prose about the input"),
])
def test_opening_checks_catch(bad, expect):
    op = ok_opening()
    op.bullets[1] = bad
    assert any(expect in p for p in opening.problems(op, sample())), opening.problems(op, sample())


def test_opening_skipped_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert opening.write(sample())["status"] == "skipped"


def test_opening_rewrites_once_then_falls_back(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    bad = ok_opening()
    bad.bullets[0] = "**How people left:** a record 99 quits."
    calls = []
    monkeypatch.setattr(opening, "_call", lambda ftext, redo=None, why=None: calls.append(why) or bad)
    r = opening.write(sample())
    assert r["status"] == "dropped" and len(calls) == 2 and calls[1]
    good = ok_opening()
    seq = iter([bad, good])
    monkeypatch.setattr(opening, "_call", lambda ftext, redo=None, why=None: next(seq))
    r = opening.write(sample())
    assert r["status"] == "kept" and r["bullets"] == good.bullets


def test_posts(tmp_path):
    """A sent edition's post, written the way run.py writes it, meets the hub's contract, and so do the committed ones."""
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-09-01", "OPM's September 2026 files: 1 joining, 2 leaving",
                     'Lead "quoted": here\n\n- item\n', sent_at="2026-11-05T17:00:00Z")
    assert run.TOPIC == "EHRI data releases"
    assert not checks.post_problems(tmp_path, {methods.SLUG: run.TOPIC}, monthly=[methods.SLUG])
    assert not checks.post_problems(ROOT, {methods.SLUG: run.TOPIC}, monthly=[methods.SLUG])
    assert [w[:4] + w[5:7] for w in posts.posted_weeks(tmp_path, methods.SLUG, monthly=True)] == ["202609"]


def test_methods_file_is_current():
    assert (ROOT / "methods" / "opm.md").read_text(encoding="utf-8") == methods.text()


def _rule_literals() -> set[str]:
    """Quoted strings and regex alternatives in the rules files; a methods page links to them instead."""
    import re as _re
    out = set()
    for f in ["facts.py", "render.py", "run.py", "data.py", "opening.py"]:
        for m in _re.findall(r'r?"([^"\n]{8,})"', (ROOT / "opm_digest" / f).read_text(encoding="utf-8")):
            out |= {m} | {part.strip("^$()?: ") for part in m.split("|")}
    return {x for x in out if len(x) >= 10 and _re.search(r"[\s\\(\[|?*+]", x)}


def test_methods_page_hard_codes_nothing_that_drifts():
    """No model id, dollar amount, number (cutoffs, series codes, lookbacks) or rule string on the page."""
    import re as _re
    md = methods.text()
    prose = _re.sub(r"\]\([^)]*\)", "]", md)
    assert not checks.methods_problems(md)
    hits = [x for x in _rule_literals() if x.lower() in prose.lower()]
    assert not hits, hits
    first, rest = md.split("\n\n", 1)
    for b in rest.strip().splitlines():
        assert b.startswith("- ") and ("](https://" in b or b.startswith("- Caveat: ")), b   # a caveat needs no link
    assert sum(b.startswith("- Caveat: ") for b in rest.splitlines()) <= 2
    for f in _re.findall(r"blob/main/(\S+?)\)", md):
        assert (ROOT / f).exists(), f


# ── the scheduled job's guards ───────────────────────────────────────────

FILES = data.parse_files(["accessions/accessions_202609_v1.parquet", "separations/separations_202609_v1.parquet",
                          "accessions/accessions_202608_v1.parquet", "separations/separations_202608_v1.parquet"])


def guard(monkeypatch, tmp_path, age_days, built):
    monkeypatch.setattr(data, "list_files", lambda: FILES)
    monkeypatch.setattr(data, "mirror_overdue", lambda newest, today: None)   # the fixed months here would age out
    monkeypatch.setattr(data, "uploaded_at",
                        lambda paths: dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=age_days))
    monkeypatch.setattr(run, "build", lambda *a, **k: built.append(a[0]) or (_ for _ in ()).throw(SystemExit(99)))


def test_scheduled_run_is_a_no_op_when_posted_or_stale(monkeypatch, tmp_path):
    built = []
    guard(monkeypatch, tmp_path, 2, built)
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-09-01", "s", "b")
    assert run.main(["--mode", "send", "--root", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    guard(monkeypatch, tmp_path, 23, built)
    assert run.main(["--mode", "send", "--root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")]) == 0
    assert built == []
    guard(monkeypatch, tmp_path, 2, built)             # fresh and unposted: builds
    with pytest.raises(SystemExit):
        run.main(["--mode", "send", "--root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")])
    assert built == ["202609"]


@pytest.mark.parametrize("args", [
    ["--month", "202608", "--mode", "send"],                      # not the newest release
    ["--month", "202609", "--mode", "send", "--example"],         # examples never send
    ["--mode", "send", "--preview-to", "x@example.org"],          # previews are drafts only
])
def test_send_refused(monkeypatch, tmp_path, args):
    guard(monkeypatch, tmp_path, 2, [])
    with pytest.raises(SystemExit) as e:
        run.main(args + ["--root", str(tmp_path), "--out", str(tmp_path / "out")])
    assert e.value.code == 2


def test_explicit_month_can_send_an_old_release(monkeypatch, tmp_path):
    """2026-11-29: --month couldn't force a release older than MAX_AGE_DAYS. Now it can (the build is reached);
    the wrong-month refusals stay."""
    built = []
    guard(monkeypatch, tmp_path, 23, built)
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-08-01", "s", "b")
    with pytest.raises(SystemExit) as e:   # guard's stand-in build stops here, before any send
        run.main(["--month", "202609", "--mode", "send", "--root", str(tmp_path), "--out", str(tmp_path / "out")])
    assert e.value.code == 99 and built == ["202609"]
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-09-01", "s", "b")   # already posted: refused
    with pytest.raises(SystemExit) as e:
        run.main(["--month", "202609", "--mode", "send", "--root", str(tmp_path), "--out", str(tmp_path / "out")])
    assert e.value.code == 2


@pytest.mark.parametrize("age", [23, None])
def test_missed_release_fails_loudly_once_posts_exist(monkeypatch, tmp_path, capsys, age):
    """A release newer than the last post but past the window used to be skipped with exit 0. Now the scheduled
    run exits MISSED_EXIT and says how to send it, so the notify job opens an issue."""
    built = []
    guard(monkeypatch, tmp_path, age or 0, built)
    if age is None:
        monkeypatch.setattr(data, "uploaded_at", lambda paths: None)
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-08-01", "s", "b")
    for mode in ("send", "draft", "dry-run"):
        assert run.main(["--mode", mode, "--root", str(tmp_path), "--out", str(tmp_path / "out")]) == run.MISSED_EXIT
    err = capsys.readouterr().err
    assert "MISSED RELEASE: OPM 202609" in err and "last month posted is 202608" in err and "--month 202609" in err
    assert built == []
    # before the first post there is nothing to have missed: quiet, exit 0
    assert run.main(["--mode", "send", "--root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")]) == 0


@pytest.mark.parametrize("newest,today,overdue", [
    # real arrivals: 202610 reached the mirror 2026-12-03, 202609 on 2026-11-04, 202608 on 2026-10-07 (lag 32-36 days)
    ("202610", dt.date(2026, 12, 5), False),
    ("202609", dt.date(2026, 12, 3), False),    # the day 202610 actually arrived
    ("202609", dt.date(2026, 12, 20), False),   # 202610 due Oct 31 + 50 days = Dec 20: the last good day
    ("202609", dt.date(2026, 12, 21), True),
    ("202610", dt.date(2027, 1, 19), False),    # across the year: 202611 due Nov 30 + 50 = Jan 19
    ("202610", dt.date(2027, 1, 20), True),
    ("202611", dt.date(2027, 2, 19), False),    # 202612 due Dec 31 + 50 = Feb 19
    ("202611", dt.date(2027, 2, 20), True),
    (None, dt.date(2026, 12, 5), True),
])
def test_mirror_overdue(newest, today, overdue):
    got = data.mirror_overdue(newest, today)
    assert bool(got) == overdue, got


def test_a_stopped_mirror_fails_every_nothing_to_do_path(monkeypatch, tmp_path, capsys):
    """If the mirror stops updating, 'already posted', 'no release' and 'old release, nothing posted yet' used to
    exit 0 and the run stayed green. With the mirror overdue they fail (exit 3) in every mode; with it current
    they stay green."""
    built = []
    guard(monkeypatch, tmp_path, 2, built)
    posts.write_post(tmp_path, run.TOPIC, methods.SLUG, "2026-09-01", "s", "b")
    args = ["--root", str(tmp_path), "--out", str(tmp_path / "out")]
    stopped = lambda newest, today: f"the newest month on the mirror is {newest}; overdue"   # noqa: E731
    for mode in ("send", "draft", "dry-run"):
        assert run.main(["--mode", mode] + args) == 0   # already posted, mirror current
    monkeypatch.setattr(data, "mirror_overdue", stopped)
    for mode in ("send", "draft", "dry-run"):
        assert run.main(["--mode", mode] + args) == 3   # already posted, mirror stopped
    assert "overdue" in capsys.readouterr().err
    guard(monkeypatch, tmp_path, 23, built)             # old release, nothing posted yet
    assert run.main(["--mode", "send", "--root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")]) == 0
    monkeypatch.setattr(data, "mirror_overdue", stopped)
    assert run.main(["--mode", "send", "--root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")]) == 3
    monkeypatch.setattr(data, "list_files", lambda: {})  # nothing on the mirror at all
    assert run.main(["--mode", "send"] + args) == 3
    assert built == []
    # an explicit --month is a person's request: the staleness rule doesn't apply to it
    monkeypatch.setattr(data, "list_files", lambda: FILES)
    assert run.main(["--month", "202610", "--mode", "dry-run"] + args) == 1


def test_sent_post_uses_the_sent_copy(monkeypatch, tmp_path):
    """A rerun after a failed push gets 'skipped: already sent'; the post must hold what Buttondown sent."""
    import types
    import topic_mail
    built = {"facts": {"repeats": {}}, "paths": {}, "prev_paths": {}, "issue": None, "opening": {"status": "skipped", "problems": []},
             "subject": "rebuilt subject", "body": "rebuilt body", "edition": "2026-09-01"}
    guard(monkeypatch, tmp_path, 2, [])
    monkeypatch.setattr(run, "build", lambda *a, **k: built)
    monkeypatch.setattr(run.facts, "repeats_alarm", lambda f: None)
    monkeypatch.setattr(topic_mail, "send", lambda *a, **k: {
        "action": "skipped: already sent or scheduled", "id": "1", "status": "sent", "subject": "sent subject",
        "body": "sent body", "publish_date": "2026-12-03T14:00:00Z"})
    assert run.main(["--mode", "send", "--root", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    meta, body = posts.read_post(posts.post_path(tmp_path, methods.SLUG, "2026-09-01"))
    assert "sent body" in body and "rebuilt body" not in body and meta["subject"] == "sent subject"


# ── regressions from the first real run (2026-11-28, September 2026 example) ──

FIX = ROOT / "tests" / "fixtures"


def real():
    """The facts Claude was given on 2026-11-28 (hires and departures still included transfers) and its attempts."""
    import json
    f = json.loads((FIX / "opm_202609_facts_2026-11-28.json").read_text())
    return f, json.loads((FIX / "opm_202609_attempts.json").read_text())


def test_real_attempt_false_positives_are_gone():
    f, attempts = real()
    op = opening.Opening(lead=attempts[1]["lead"], bullets=attempts[1]["bullets"])
    p = opening.problems(op, f)
    # "It lists 22,163 hires ... in all" names the file; "...the Department of Defense." ends a sentence
    assert not any("file total described" in x or "agency name not in" in x or "'Compared'" in x for x in p), p
    # what is left is the style the user asked for after these were written: fewer numbers, shorter, no file jargon
    assert p and all(any(k in x for k in ("figures; use at most", "too long", "bullets; write", "jargon")) for x in p), p


def test_real_text_with_a_wrong_agency_or_month_claim_is_caught():
    f, attempts = real()
    lead = attempts[1]["lead"]
    bad = opening.Opening(lead=lead.replace("Department of Interior", "Department of Energy"),
                          bullets=["**Hires:** 22,163 people were hired in September.",
                                   "**Agencies:** most departures at the Department of Veterans Affairs (3,335).",
                                   "**Headcount:** up 7,811 from August's first snapshot."])
    p = opening.problems(bad, f)
    assert any("Department of Energy" in x for x in p)
    assert any("file total described" in x for x in p)
    assert any("wrong direction" in x for x in p)
    good = opening.Opening(lead="Deferred resignations reached 1,133, most at the Department of Interior.",
                           bullets=["**Hiring up:** Department of Treasury hires rose to 1,229 from 708 in "
                                               "August.", "**Agencies:** most departures at the "
                                               "Department of Veterans Affairs (3,335).",
                                               "**Departures up:** the Department of Interior lists 1,808, up 1,075."])
    assert opening.problems(good, f) == []


def test_count_figures_skips_series_codes_and_years():
    assert opening.count_figures("IT management (2210): 730 hires; effective September 2025 to November 2025") == 1


def test_lead_is_the_biggest_real_change_and_standing_facts_show_only_when_changed():
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    assert render.lead(f) == ("The biggest change in OPM's September 2026 data: deferred resignations, up 1,096 from "
                              "August.")   # one number in the lead
    f["agencies"]["prev_most_accessions"] = [{"agency": "Department of Defense", "agency_code": "DD", "n": 1}]
    f["prev_top_separation_type"] = "voluntary retirement"
    b = render.bullets(f)
    assert any(x.startswith("**Most hires:** the Veterans Affairs Department") and "the Defense Department" in x for x in b)
    assert any(x.startswith("**How people left:** quits were the most common way out") for x in b)


def test_repeat_alarm_fires_only_at_a_processing_error_scale():
    """Repeats are always counted. The alarm (threshold in config/opm.yaml) fires only when a big share of a file
    repeats the previous month's; September 2026's 721 of 22,163 hire rows and 460 of 14,350 departure rows don't."""
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    assert f["repeats"] == {"accessions": 721, "separations": 460}
    assert facts.repeats_alarm(f) == [] and render.unusual(f) is None
    assert 721 / 22163 < facts.REPEAT_ALARM_SHARE
    f["repeats"] = {"accessions": 721, "separations": 10345}
    f["separations"]["total"] = 14350
    if 10345 / 14350 >= facts.REPEAT_ALARM_SHARE:
        assert facts.repeats_alarm(f) == ["separations"]
        assert render.unusual(f) == ("OPM's September departures file repeats about 10,000 rows from August's, which "
                                     "looks like a processing error; counts include them.")
    assert render.about(10345) == "10,000" and render.about(721) == "720" and render.about(46) == "46"
    b = render.bullets(json.loads((FIX / "opm_202609_facts.json").read_text()))
    rif = next(x for x in b if x.startswith("**Reductions in force:**"))
    assert rif == "**Reductions in force:** 76, up 2 from August. Most were at the State Department (43)."


# ── README: short enough not to go out of date (no numbers, model ids or dollar amounts; links the data and site) ──
README = Path(__file__).resolve().parents[1] / "README.md"
MUST_LINK = ["https://huggingface.co/datasets/impactproject/opm-ehri-data", "https://data-stories.abigailhaddad.com/opm/"]


def test_readme():
    assert not checks.readme_problems(README, must_link=MUST_LINK)


def test_prompt_matches_what_the_email_prints():
    """2026-11-29: the prompt said a caveat (and a "Since" list and file links) were printed below Claude's text;
    none were. The model is now given the exact late-reporting line the email prints, and told nothing else follows."""
    f = sample()
    f["file_versions"] = [1]
    mf = opening.model_facts(f)
    assert "caveat_printed_below_your_text" not in mf
    assert mf["late_reporting_line_printed_below_your_text"] == render.late_line(f)
    b = render.body(f, {}, None, {"lead": "L.", "bullets": ["**A:** x.", "**B:** y.", "**C:** z."]})
    assert render.late_line(f) in b
    assert render.caveat(f) not in b and "first-report numbers" not in b
    assert "Since" not in opening.SYSTEM and "a note on late reporting and links to the files" not in opening.SYSTEM
    assert "late_reporting_line_printed_below_your_text" in opening.SYSTEM


def test_headings_biggest_change_top_item_and_the_numbers():
    """2026-11-29: the opening item gets a heading, as in the other topics. For this monthly data email the code
    lead is the month's biggest change, so its heading says that; a lead that names no change gets none."""
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    b = render.body(f, {}, None)
    paras = b.split("\n\n")
    assert paras[0] == "## Biggest change" and paras[1] == render.lead(f) and paras[2] == "## The month's numbers"
    assert paras[3].startswith("- **Hires:**")
    assert b.count("## ") == 2 and not re.search(r"^## .*\d", b, flags=re.M)        # no counts in headings
    # the scorecard keeps the row the lead draws on (the same rows every month)
    assert "- **Deferred resignations:** 1,133" in b
    # no large change: the lead is an opening line, no heading over it
    s = sample()
    s["file_versions"] = [1]
    b = render.body(s, {}, None)
    assert b.startswith("OPM's September 2026 data is out, with no large changes") and "Biggest change" not in b
    assert "\n## The month's numbers\n" in b
    # Claude's opening (--llm): Top item, then More this month
    b = render.body(s, {}, None, {"lead": "L.", "bullets": ["**A:** x."]})
    assert b.startswith("## Top item\n\nL.\n\n## More this month\n\n- **A:** x.")


def test_lead_number_is_not_repeated_in_the_bullets():
    """September 2026: the lead's "deferred resignations, up 1,096 from August" was repeated in the bullet
    "Deferred resignations: 1,133, up 1,096 from August; ...". The bullet keeps its count, not the change."""
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    assert render.lead_key(f) == "drp"
    body = render.body(f, {}, None)
    assert body.count("1,096") == 1
    assert "- **Deferred resignations:** 1,133; the most at the Interior Department (829)." in body
    assert "- **Reductions in force:** 76, up 2 from August." in body          # other bullets keep their change
    # the same for each kind of lead
    assert render.bullets(f, skip="in_month_hires")[0] == "**Hires:** 18,044 took effect in September."
    assert render.bullets(f, skip="rise_hires0")[2] == "**Biggest rise in hires:** the Treasury Department, to 1,219."


def test_one_style_for_department_names_and_plain_job_categories():
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    body = render.body(f, {}, None)
    assert "the Department of" not in body
    assert "the Treasury Department" in body and "the Interior Department" in body
    assert ("**First hires in 24 months in these OPM job categories:** Railroad Retirement Claims Examining at the "
            "Railroad Retirement Board and Securities Compliance Examining at the Securities and Exchange Commission.") \
        in body


# ── transfers between agencies (2026-12-01): not hires or departures ──

def test_transfers_are_not_hires_or_departures():
    """Every accessions row used to count as a hire and every separations row as a departure, transfers included.
    Codes and labels are OPM's (FedScope Data Definitions, pp. 3-4 and 12-13; the same in every file on the mirror).
    A mass transfer in (Aug 2022: 14,938 rows moved into Defense's military treatment facilities) is not hiring."""
    acc = pd.concat([acc_rows([(*VA, "2210", "INFORMATION TECHNOLOGY MANAGEMENT", "202609")] * 2),
                     acc_rows([(*IN, "2210", "INFORMATION TECHNOLOGY MANAGEMENT", "202609")] * 6, "TRANSFER IN - MASS TRANSFER"),
                     acc_rows([(*IN, "0993", "RAILROAD RETIREMENT CLAIMS", "202609")], "TRANSFER IN - INDIVIDUAL TRANSFER")],
                    ignore_index=True)
    sep = sep_rows([(*VA, "VHA", "QUIT", "N", "202609", "0610")]
                   + [(*IN, "NPS", "TRANSFER OUT - INDIVIDUAL TRANSFER", "N", "202609", "2210")] * 4
                   + [(*IN, "NPS", "TRANSFER OUT - MASS TRANSFER", "N", "202608", "2210")]
                   + [(*ST, "DEPARTMENT OF STATE", "REDUCTION IN FORCE (RIF)", "N", "202609", "0201")])
    pacc = acc_rows([(*VA, "2210", "INFORMATION TECHNOLOGY MANAGEMENT", "202608")])
    psep = sep_rows([(*VA, "VHA", "QUIT", "N", "202608", "0610")])
    history = {data.prev_month("202609", i): {"2210"} for i in range(1, 25)}
    f = facts.compute("202609", acc, sep, "202608", pacc, psep, history=history)
    assert f["file_rows"] == {"accessions": 9, "separations": 7, "prev_accessions": 1, "prev_separations": 1}
    assert f["accessions"] == {"total": 2, "in_month": 2, "earlier": 0, "prev_total": 1, "prev_in_month": 1}
    assert f["separations"]["total"] == 2 and f["separations"]["in_month"] == 2
    assert f["transfers"] == {"in": 7, "out": 5, "in_in_month": 7, "out_in_month": 4, "prev_in": 0, "prev_out": 0}
    # every row is a hire, a departure or a transfer
    assert f["accessions"]["total"] + f["transfers"]["in"] == f["file_rows"]["accessions"]
    assert f["separations"]["total"] + f["transfers"]["out"] == f["file_rows"]["separations"]
    assert [x["agency_code"] for x in f["agencies"]["most_accessions"]] == ["VA"]          # Interior's 7 are transfers
    assert [x["agency_code"] for x in f["agencies"]["accessions_up"]] == ["VA"]
    assert "IN" not in [x["agency_code"] for x in f["agencies"]["most_separations"]]
    assert [t["label"] for t in f["separation_types"]] == ["quit", "reduction in force"]
    tech = {t["series_code"]: t for t in f["tech"]}
    assert tech["2210"]["accessions"] == 2 and tech["2210"]["separations"] == 0
    assert f["rare_series"] == []            # the only 0993 row is a transfer in, not a first hire
    assert f["rif"]["total"] == 1
    b = render.bullets(f)
    assert "- **Hires:** 2 took effect in September, up 1 from August." in "\n".join("- " + x for x in b)


def test_transfer_codes_that_change_meaning_fail_loudly():
    acc = acc_rows([(*VA, "2210", "X", "202609")], "TRANSFER IN - INDIVIDUAL TRANSFER")
    assert facts.transfers(acc, "accession").tolist() == [True]
    relabelled = acc.assign(accession_category="NEW HIRE - COMPETITIVE SERVICE APPOINTMENT")   # AA, another meaning
    with pytest.raises(ValueError, match="transfer codes"):
        facts.transfers(relabelled, "accession")
    recoded = acc.assign(accession_category_code="AF")                       # a transfer under a new code
    with pytest.raises(ValueError, match="transfer codes"):
        facts.transfers(recoded, "accession")
    sep = sep_rows([(*VA, "VHA", "TRANSFER OUT - MASS TRANSFER", "N", "202609", "0610")]).assign(separation_category_code="SZ")
    with pytest.raises(ValueError, match="transfer codes"):
        facts.transfers(sep, "separation")
    with pytest.raises(KeyError):            # no code column: no silent guess from labels
        facts.transfers(acc.drop(columns="accession_category_code"), "accession")


def test_september_2026_without_transfers_reconciles_with_the_email_sent():
    """The September 2026 email (posts/opm/2026-09-01.md) said 18,414 hires and 11,397 departures took effect in
    September; 370 and 836 of those were transfers between agencies. Rows: 22,163 accessions = 21,717 hires + 446
    transfers in; 14,350 separations = 13,241 departures + 1,109 transfers out (checked with DuckDB on the files)."""
    import json
    f = json.loads((FIX / "opm_202609_facts.json").read_text())
    sent = (ROOT / "posts" / "opm" / "2026-09-01.md").read_text()
    assert "**Hires:** 18,414 took effect" in sent and "**Departures:** 11,397 took effect" in sent
    assert f["accessions"]["in_month"] + f["transfers"]["in_in_month"] == 18414
    assert f["separations"]["in_month"] + f["transfers"]["out_in_month"] == 11397
    assert (f["accessions"]["total"], f["transfers"]["in"], f["file_rows"]["accessions"]) == (21717, 446, 22163)
    assert (f["separations"]["total"], f["transfers"]["out"], f["file_rows"]["separations"]) == (13241, 1109, 14350)
    b = render.bullets(f, skip=render.lead_key(f))
    assert b[0] == "**Hires:** 18,044 took effect in September, down 204 from August."
    assert b[1] == "**Departures:** 10,561 took effect in September, up 750 from August."
    # with transfers, Health and Human Services led (up 527 to 1,019); without them Treasury does (up 516 to 1,219)
    assert b[2] == "**Biggest rise in hires:** the Treasury Department, up 516 to 1,219."
    assert facts.repeats_alarm(f) == []      # repeats are measured against every row of the file


def test_a_capped_list_says_how_many_were_left_out():
    """2026-12-01 rule: when a cap cuts a list, the email says how many weren't shown, from the same variables. The
    only list the email cuts is the first-hires series (render.RARE_SHOW); agencies, departure types and deferred
    resignations show one leader ("Most hires", "Biggest rise", "the most at"), not a cut list."""
    f = sample()
    one = f["rare_series"][0]
    for k in range(1, render.RARE_SHOW + 3):
        f["rare_series"] = [dict(one, series=f"Series {i}") for i in range(k)]
        line = next(x for x in render.bullets(f) if x.startswith("**First hires"))
        shown = sum(f"Series {i} at" in line for i in range(k))
        assert shown == min(k, render.RARE_SHOW)
        if k > render.RARE_SHOW:
            assert line.endswith(f", and {k - shown} more series.")
        else:
            assert "more series" not in line


# ── a failed GitHub lookup of the release issue is a problem, not "no issue yet" ──

class _Resp:
    def __init__(self, status, payload=None):
        self.status_code, self._p, self.links = status, payload or [], {}

    def json(self):
        return self._p


ISSUE = {"number": 7, "html_url": "https://github.com/x/7", "title": "EHRI Data Update 2026-12-03", "created_at": "2026-12-03",
         "body": "**New months:** `accessions/accessions_202610_v1.parquet`"}


def test_release_issue_none_only_when_github_was_read(monkeypatch):
    monkeypatch.setattr(data.requests, "get", lambda *a, **k: _Resp(200, [ISSUE]))
    assert data.release_issue("202610")["number"] == 7
    assert data.release_issue("202611") is None          # read fine, no such issue yet
    monkeypatch.setattr(data.requests, "get", lambda *a, **k: _Resp(403))
    with pytest.raises(data.IssueLookupError):
        data.release_issue("202610")

    def down(*a, **k):
        raise data.requests.ConnectionError("no route")
    monkeypatch.setattr(data.requests, "get", down)
    with pytest.raises(data.IssueLookupError):
        data.release_issue("202610")


def _stub_build(monkeypatch, issue_fn):
    """run.build with the data reading replaced: only the issue lookup is real."""
    files = data.parse_files([data.path(k, m, 1) for k in ("accessions", "separations")
                                for m in ("202609", "202610")])
    monkeypatch.setattr(run, "load", lambda *a, **k: pd.DataFrame({"occupational_series_code": ["0301"]}))
    monkeypatch.setattr(run.facts, "compute", lambda *a, **k: {"x": 1})
    monkeypatch.setattr(run.render, "body", lambda *a, **k: "B")
    monkeypatch.setattr(run.render, "subject", lambda f: "S")
    monkeypatch.setattr(data, "release_issue", issue_fn)
    return files


def test_build_records_a_failed_issue_lookup_and_not_a_missing_issue(monkeypatch, tmp_path):
    from topic_mail import LLMCheck

    def broken(m, token=None):
        raise data.IssueLookupError("GitHub answered 502")
    files = _stub_build(monkeypatch, broken)
    llm = LLMCheck(env=None)
    run.build("202610", files, tmp_path, use_llm=False, llm=llm)
    assert len(llm.sources_down) == 1 and "502" in llm.problems[0]
    files = _stub_build(monkeypatch, lambda m, token=None: None)   # no issue yet: fine
    llm = LLMCheck(env=None)
    assert run.build("202610", files, tmp_path, use_llm=False, llm=llm)["issue"] is None and llm.problems == []


def test_a_failed_issue_lookup_holds_the_send_but_not_a_draft(monkeypatch, tmp_path, capsys):
    import topic_mail
    from topic_mail import HeldSend

    def fake_build(month, files, cache, use_llm, llm=None):
        llm.source_down("GitHub release-issue lookup", "502")
        return {"facts": {"repeats": {}}, "paths": {}, "prev_paths": {}, "issue": None,
                "opening": {"status": "skipped", "problems": []}, "subject": "S", "body": "B", "edition": "2026-09-01"}
    guard(monkeypatch, tmp_path, 2, [])
    monkeypatch.setattr(run, "build", fake_build)
    monkeypatch.setattr(run.facts, "repeats_alarm", lambda f: None)
    modes = []

    def fake_send(topic, subject, body, edition, mode, preview_to, llm=None):
        modes.append(mode)
        if mode == "send" and llm.problems:
            raise HeldSend(llm.problems, {"action": "draft"})
        return {"action": "created"}
    monkeypatch.setattr(topic_mail, "send", fake_send)
    args = ["--root", str(tmp_path), "--out", str(tmp_path / "out")]
    assert run.main(["--mode", "send"] + args) == 3
    assert "HELD" in capsys.readouterr().err
    assert run.main(["--mode", "draft"] + args) == 0
    assert modes == ["send", "draft"]
