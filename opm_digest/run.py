"""Build (and optionally send) the OPM email for the newest release.

    python -m opm_digest.run --mode dry-run --out out/            # newest release, files only
    python -m opm_digest.run --month 202608 --mode draft --example --preview-to you@example.org

With no --month this is the scheduled job: it builds the newest month on the Hugging Face mirror (with both an
accessions and a separations file) when that month is newer than every month in posts/opm/ and reached the mirror in
the past MAX_AGE_DAYS days. When it is newer than the last posted month but older than that, a release was missed:
the run exits MISSED_EXIT with a message saying so (the workflow's notify job opens an issue), until someone sends it
with --month <that month> --mode send or a newer release arrives. Before the first post there is nothing to have
missed, so an old release is skipped quietly (exit 0); the topic starts with the next fresh release, or with an
explicit --month send. A scheduled run also fails (exit 3) when the mirror itself looks stopped: the month after the
newest one is overdue by data.mirror_overdue's rule (the daily_check that feeds the mirror is not this repo's). mode=send is refused for an --example, a --month that isn't the newest release, a month
already posted, and (without --month) an old release; an explicit --month of the newest unposted release may be
sent whatever its age. --mode dry-run writes out/ only; draft saves a checked Buttondown draft; send sends to the
topic's subscribers. The written lead needs ANTHROPIC_API_KEY; it is off unless --llm is passed; the code-written email is the default.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from topic_mail import HELD_EXIT, HeldSend, LLMCheck, posts, quiet_exit

from . import data, facts, opening, quirks, render
from .methods import SLUG

TOPIC = facts.TEXT["tag"]   # the Buttondown tag: config/opm.yaml text:

MAX_AGE_DAYS = 10
MISSED_EXIT = 4   # a release newer than the last post went unsent past MAX_AGE_DAYS
COLS = ["agency_code", "agency", "agency_subelement", "agency_subelement_code", "occupational_series_code",
        "occupational_series", "personnel_action_effective_date_yyyymm"]


def log(x) -> None:
    print(json.dumps(x, default=str), file=sys.stderr)


def load(p: str | None, cache: Path, columns=None) -> pd.DataFrame | None:
    return pd.read_parquet(data.download(p, cache), columns=columns) if p else None


def build(month: str, files: dict, cache: Path, use_llm: bool, llm: LLMCheck | None = None) -> dict:
    prev = data.prev_month(month)
    paths = {"accessions": data.first(files, "accessions", month),
             "separations": data.first(files, "separations", month),
             "employment": data.first_report(files, "employment", month)}
    prev_paths = {k: data.first_report(files, k, prev) for k in data.KINDS}
    hist_paths = {m: data.latest(files, "accessions", m) for m in (data.prev_month(month, i)
                                                                    for i in range(1, facts.RARE_LOOKBACK + 1))}
    hist_paths = {m: p for m, p in hist_paths.items() if p}
    log({"month": month, "files": paths, "prev_first_files": prev_paths, "history_months": len(hist_paths)})
    acc, sep = load(paths["accessions"], cache), load(paths["separations"], cache)
    pacc, psep = load(prev_paths["accessions"], cache), load(prev_paths["separations"], cache)
    if (pacc is None) != (psep is None):
        pacc = psep = None
    emp = pemp = None
    if paths["employment"]:
        emp = facts.n_rows(load(paths["employment"], cache, ["count"]))
        if prev_paths["employment"]:
            pemp = facts.n_rows(load(prev_paths["employment"], cache, ["count"]))
    found = None
    if paths["employment"] and prev_paths["employment"]:   # oddities in the employment file, against last month's
        profiles = [quirks.profile(pq.read_table(data.download(p, cache)))
                    for p in (paths["employment"], prev_paths["employment"])]
        found = quirks.compare(*profiles)
        log({"quirks": {k: len(v) for k, v in found.items() if isinstance(v, list)}})
    history = {m: set(load(p, cache, ["occupational_series_code"])["occupational_series_code"].astype("string")
                      .str.strip().dropna()) for m, p in hist_paths.items()}
    f = facts.compute(month, acc, sep, prev, pacc, psep, emp, pemp, history, found)
    f["file_versions"] = sorted({int(data.FILE_RE.match(paths[k]).group(3)) for k in ("accessions", "separations")})
    issue = None
    try:
        issue = data.release_issue(month, os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))
    except data.IssueLookupError as exc:   # None means "no issue yet"; a failed lookup holds a send instead
        (llm or LLMCheck(env=None)).source_down("GitHub release-issue lookup", exc)
    op = opening.write(f) if use_llm else {"status": "skipped", "problems": ["off (pass --llm)"], "attempts": []}
    kept = op if op["status"] == "kept" else None
    body = render.body(f, paths, issue, kept)
    return {"facts": f, "paths": paths, "prev_paths": prev_paths, "issue": issue, "opening": op,
            "subject": render.subject(f), "body": body, "edition": data.edition(month)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="opm-digest")
    ap.add_argument("--month", help="YYYYMM to build (default: the newest release, scheduled-job rules)")
    ap.add_argument("--mode", choices=["dry-run", "draft", "send"], default="dry-run")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--cache", type=Path, default=Path("data/hf"))
    ap.add_argument("--root", type=Path, default=Path("."), help="repo root holding posts/")
    ap.add_argument("--llm", action="store_true", help="add the Claude-written opening (off: the code-written email reads better)")
    ap.add_argument("--preview-to", action="append", default=[])
    ap.add_argument("--example", action="store_true",
                    help="label the draft as an example (subject and edition), so it never counts as the real one")
    a = ap.parse_args(argv)
    if a.preview_to and a.mode != "draft":
        ap.error("--preview-to needs --mode draft (a test copy of a draft, never a send)")
    if a.example and a.mode == "send":
        ap.error("--example never sends; use --mode draft")
    files = data.list_files()
    newest = data.newest_release(files)
    month = a.month or newest
    # "Nothing to do" is only true while the mirror is still being fed: a stopped mirror looks the same (data.mirror_overdue).
    overdue = None if a.month else data.mirror_overdue(newest, dt.datetime.now(dt.timezone.utc).date())
    problems = [overdue] if overdue else []
    if not month or ("accessions", month) not in files or ("separations", month) not in files:
        log({"no_release": month, "problems": problems})
        return quiet_exit(problems, TOPIC) if not a.month else 1
    posted = [w[:4] + w[5:7] for w in posts.posted_weeks(a.root, SLUG, monthly=True)]   # YYYYMM of each month sent
    is_posted = month in posted or bool(posted and month <= posted[-1])
    up = data.uploaded_at([data.first(files, "accessions", month), data.first(files, "separations", month)])
    age = (dt.datetime.now(dt.timezone.utc) - up).days if up else None
    log({"newest_release": newest, "month": month, "posted": posted[-3:], "uploaded": up, "age_days": age})
    if not a.month and is_posted:
        log({"nothing_to_do": f"{month} already posted", "problems": problems})
        return quiet_exit(problems, TOPIC)
    stale = age is None or age > MAX_AGE_DAYS
    if not a.month and stale:
        when = "an unknown number of" if age is None else age
        if posted:   # newer than the last post, never sent: say so loudly
            msg = (f"MISSED RELEASE: OPM {month} reached the mirror {when} days ago (over {MAX_AGE_DAYS}) and was "
                   f"never sent; the last month posted is {posted[-1]}. Send it with: python -m opm_digest.run "
                   f"--month {month} --mode send")
            log({"missed_release": msg})
            print(msg, file=sys.stderr)
            return MISSED_EXIT
        log({"nothing_to_do": f"{month} reached the mirror {when} days ago (over {MAX_AGE_DAYS}) and nothing has "
                              "been posted yet; the first email goes with the next release (or an explicit --month)",
                              "problems": problems})
        return quiet_exit(problems, TOPIC)
    if a.mode == "send" and ((a.month and a.month != newest) or is_posted or (not a.month and stale)):
        ap.error(f"refusing to send {month}: only the newest release ({newest}), unsent, is ever sent (and without "
                 f"--month only when under {MAX_AGE_DAYS} days old)")

    llm = LLMCheck(env=None)   # no key needed for the code-written email; it records sources that couldn't be read
    e = build(month, files, a.cache, use_llm=a.llm, llm=llm)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{month}_facts.json").write_text(json.dumps(e["facts"], indent=1, default=str))
    (a.out / f"{month}_opening.json").write_text(json.dumps(e["opening"], indent=1, default=str))
    (a.out / f"{month}_opm.md").write_text(e["subject"] + "\n\n" + e["body"])
    alarm = facts.repeats_alarm(e["facts"])
    if alarm:   # the workflow opens a GitHub issue from this file (a processing error upstream, most likely)
        r, fl = e["facts"]["repeats"], e["facts"]
        detail = {k: {"repeated_rows": r[k], "rows": fl[k]["total"], "share": round(r[k] / fl[k]["total"], 4),
                      "file": e["paths"][k], "previous_file": e["prev_paths"][k]} for k in alarm}
        (a.out / f"{month}_repeat_alarm.json").write_text(json.dumps(
            {"month": month, "threshold_share": facts.REPEAT_ALARM_SHARE, "files": detail}, indent=1))
        log({"repeat_alarm": detail})
    log({"opening": e["opening"]["status"], "opening_problems": e["opening"]["problems"],
         "issue": (e["issue"] or {}).get("url"), "file": str(a.out / f"{month}_opm.md")})
    if a.mode != "dry-run":
        from topic_mail import send
        subject = (facts.TEXT["example_prefix"] if a.example else "") + e["subject"]
        edition = e["edition"] + ("-example" if a.example else "")
        try:
            r = send(TOPIC, subject[:250], e["body"], edition=edition, mode=a.mode, preview_to=a.preview_to or None,
                     llm=llm)
        except HeldSend as held:   # the draft is saved; the failed run is the alert, and the next daily run retries
            log({"HELD": held.problems})
            return HELD_EXIT
        log({"topic": TOPIC, "edition": edition, **{x: r.get(x) for x in ("action", "id", "status")}})
        if a.mode == "send" and not a.example and posts.was_sent(r):
            s_subject, s_body, s_at = posts.sent_copy(r, e["subject"], e["body"])   # what Buttondown has, on a rerun
            p = posts.write_post(a.root, TOPIC, SLUG, e["edition"], s_subject, s_body, sent_at=s_at)
            log({"post": str(p)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
