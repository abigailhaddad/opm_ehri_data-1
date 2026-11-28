"""The email, in Markdown, from facts.compute(). Every number is read from the facts dict; no arithmetic here
except the sum of the separation categories not listed by name (shown as "N in other categories")."""
from __future__ import annotations

import re

from . import data
from .methods import footer

PLURAL = {   # facts.SEPARATION_LABELS value -> (singular, plural)
    "quit": ("quit", "quits"),
    "voluntary retirement": ("voluntary retirement", "voluntary retirements"),
    "early-out retirement": ("early-out retirement", "early-out retirements"),
    "other retirement": ("other retirement", "other retirements"),
    "termination (expired appointment or other)": ("termination (expired appointment or other)",
                                                   "terminations (expired appointment or other)"),
    "transfer to another agency": ("transfer to another agency", "transfers to another agency"),
    "mass transfer out": ("mass transfer out", "mass transfers out"),
    "reduction in force": ("reduction in force", "reductions in force"),
    "other separation": ("other separation", "other separations"),
}
SHOW_TYPES = 5
HOW = "https://data-stories.abigailhaddad.com/opm/#how"


def n(x: int) -> str:
    return f"{x:,}"


def noun(k: int, label: str) -> str:
    s, p = PLURAL.get(label, (label, label))
    return f"{n(k)} {s if k == 1 else p}"


def and_list(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def span(months: list[str]) -> str:
    if not months:
        return ""
    if len(months) == 1:
        return data.month_label(months[0])
    return f"{data.month_label(months[0])} to {data.month_label(months[-1])}"


# Departments called by their short name in ordinary writing: "Department of Interior" -> "the Interior Department".
SHORT_DEPARTMENTS = {"Interior", "State", "Defense", "Justice", "Treasury", "Labor", "Commerce", "Energy", "Education",
                     "Agriculture", "Transportation"}
MILITARY = {"Army", "Navy", "Air Force"}


def the(agency: str) -> str:
    """An agency's name as it reads in a sentence: 'Department of Interior' -> 'the Interior Department',
    'Department of the Army' -> 'the Army', 'Social Security Administration' -> 'the Social Security
    Administration'. Other names keep OPM's wording, with "the" in front."""
    a = " ".join(agency.split())
    if a.lower().startswith("the "):
        return a
    m = re.fullmatch(r"Department of (?:the )?(.+)", a)
    if m and m.group(1) in SHORT_DEPARTMENTS:
        return f"the {m.group(1)} Department"
    if m and m.group(1) in MILITARY:
        return f"the {m.group(1)}"
    return f"the {a}"


def series_name(s: str) -> str:
    """'IT management (2210)' -> 'IT management': series codes stay out of the text."""
    return re.sub(r"\s*\(\d{4}\)$", "", s)


def subject(f: dict) -> str:
    m = data.month_label(f["month"])
    return f"OPM's {m} workforce data is out"


LEAD_MIN_DIFF = 100   # a lead change must move at least this many people (no "RIFs tripled, 2 to 6")
LEAD_MIN_BASE = 20    # and start from at least this many, so the ratio means something


def _measures(f: dict) -> list[tuple[str, int, int]]:
    """(phrase, now, before) for the lead: same-stage counts in both months."""
    out = [("hires that took effect in the month", f["accessions"]["in_month"], f["accessions"]["prev_in_month"]),
           ("departures that took effect in the month", f["separations"]["in_month"], f["separations"]["prev_in_month"])]
    drp = f.get("drp")
    if drp and "prev_total" in drp:
        out.append(("deferred resignations", drp["total"], drp["prev_total"]))
    if "prev_total" in f["rif"]:
        out.append(("reductions in force", f["rif"]["total"], f["rif"]["prev_total"]))
    for x in f["agencies"].get("accessions_up") or []:
        out.append((f"hires at {the(x['agency'])}", x["n"], x["prev"]))
    for x in f["agencies"].get("separations_up") or []:
        out.append((f"departures at {the(x['agency'])}", x["n"], x["prev"]))
    return out


def lead(f: dict) -> str:
    """The largest relative change, among changes of at least LEAD_MIN_DIFF people from at least LEAD_MIN_BASE."""
    m, pm = data.month_label(f["month"]), data.month_name(f["prev_month"])
    if not f["comparable"]:
        return f"OPM's {m} data is out. The mirror has no first report for {pm}, so there are no comparisons this month."
    cands = [(max(a, b) / min(a, b), ph, a, b) for ph, a, b in _measures(f) if min(a, b) >= LEAD_MIN_BASE and abs(a - b) >= LEAD_MIN_DIFF]
    if not cands:
        return f"OPM's {m} data is out, with no large changes from {pm}."
    _, ph, a, b = max(cands, key=lambda c: c[0])
    return f"The biggest change in OPM's {m} data: {ph}, {n(a)}, {'up' if a > b else 'down'} from {n(b)} in {pm}."


def _move(cur: int, prev: int, pm: str) -> str:
    d = cur - prev
    return f"the same as {pm}" if d == 0 else f"{'up' if d > 0 else 'down'} {n(abs(d))} from {pm}"


def bullets(f: dict) -> list[str]:
    """Changes from the previous month's first report; standing facts (who is biggest, how people usually leave)
    only when they changed."""
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    a, s = f["accessions"], f["separations"]
    out = []
    if f["comparable"]:
        out += [f"**Hires:** {n(a['in_month'])} took effect in {mn}, {_move(a['in_month'], a['prev_in_month'], pm)}.",
                f"**Departures:** {n(s['in_month'])} took effect in {mn}, {_move(s['in_month'], s['prev_in_month'], pm)}."]
    else:
        out += [f"**Hires:** {n(a['in_month'])} took effect in {mn}.",
                f"**Departures:** {n(s['in_month'])} took effect in {mn}."]
    ag = f["agencies"]
    if ag.get("accessions_up"):
        x = ag["accessions_up"][0]
        out.append(f"**Biggest rise in hires:** {the(x['agency'])}, up {n(x['diff'])} to {n(x['n'])}.")
    if ag.get("separations_up"):
        x = ag["separations_up"][0]
        out.append(f"**Biggest rise in departures:** {the(x['agency'])}, up {n(x['diff'])} to {n(x['n'])}.")
    for k, prevk, what in (("most_accessions", "prev_most_accessions", "hires"),
                           ("most_separations", "prev_most_separations", "departures")):
        cur, prev = ag[k][:1], ag.get(prevk) or []
        if cur and prev and cur[0]["agency_code"] != prev[0]["agency_code"]:
            out.append(f"**Most {what}:** {the(cur[0]['agency'])} ({n(cur[0]['n'])}), taking over from "
                       f"{the(prev[0]['agency'])}, which led in {pm}.")
    types = f["separation_types"]
    if types and f.get("prev_top_separation_type") and types[0]["label"] != f["prev_top_separation_type"]:
        out.append(f"**How people left:** {PLURAL.get(types[0]['label'], (0, types[0]['label']))[1]} were the most "
                   f"common way out ({n(types[0]['n'])}), replacing {PLURAL.get(f['prev_top_separation_type'], (0, f['prev_top_separation_type']))[1]}.")
    drp = f.get("drp")
    if drp and (drp["total"] or drp.get("prev_total")):
        b = f"**Deferred resignations:** {n(drp['total'])}"
        if "prev_total" in drp:
            b += f", {_move(drp['total'], drp['prev_total'], pm)}"
        if drp.get("repeated"):
            b += f", not counting {n(drp['repeated'])} {'row' if drp['repeated'] == 1 else 'rows'} that repeat {pm}'s file"
        if drp["total"] and drp["top"]:
            b += f"; the most at {the(drp['top'][0]['agency'])} ({n(drp['top'][0]['n'])})"   # largest, not a majority
        out.append(b + ".")
    rif = f["rif"]
    if rif["total"] or rif.get("prev_total") or rif.get("repeated"):
        b = f"**Reductions in force:** {n(rif['total'])}" + (" new this month" if f.get("repeats_excluded") else "")
        if "prev_total" in rif:
            b += f", {_move(rif['total'], rif['prev_total'], pm)}"
        top = rif.get("largest")
        if rif.get("repeated"):        # repeats are left out of the count above and of the comparison
            rt = rif.get("repeated_top") or {}
            b += f", not counting {n(rif['repeated'])} {'row' if rif['repeated'] == 1 else 'rows'} that repeat {pm}'s file"
            if rt and rt["n"] * 2 > rif["repeated"]:
                b += f" ({n(rt['n'])} of them at {the(rt['agency'])})" if rt["n"] != rif["repeated"] else f" (all at {the(rt['agency'])})"
        b += "."
        if top and rif["total"]:
            rep = top.get("repeated_from_prev", 0)
            if rep and rep == top["n"]:
                b += (f" The largest group, {n(top['n'])} at {the(top['agency'])}, were already in {pm}'s file, "
                      "so they aren't new this month.")
            elif rep:
                b += f" The largest group was at {the(top['agency'])} ({n(top['n'])}); {n(rep)} of those were already in {pm}'s file."
            else:
                b += f" The largest group was at {the(top['agency'])} ({n(top['n'])})."
        out.append(b)
    emp = f.get("employment")
    if emp:
        b = f"**Headcount:** {n(emp['total'])} employees"
        if "prev_total" in emp:
            b += f", {_move(emp['total'], emp['prev_total'], pm)}"
        out.append(b + ".")
    tech = []
    for t in f["tech"]:
        if f["comparable"]:
            tech.append(f"{series_name(t['series'])}: {_count(t['accessions'], 'hire')} ({_signed(t['accessions'] - t['prev_accessions'])}), "
                        f"{_count(t['separations'], 'departure')} ({_signed(t['separations'] - t['prev_separations'])})")
        else:
            tech.append(f"{series_name(t['series'])}: {_count(t['accessions'], 'hire')}, {_count(t['separations'], 'departure')}")
    if tech:
        out.append("**Tech jobs:**" + "".join(f"\n  - {x[:1].upper()}{x[1:]}" for x in tech))   # one short sub-line per series
    rare = f.get("rare_series") or []
    if rare:
        items = [f"{r['series']} jobs at {and_list([the(x) for x in r['agencies']])}" for r in rare[:3]]
        out.append(f"**First hires in {rare[0]['months_checked']} months:** {and_list(items)}"
                   + (f", and {len(rare) - 3} more series" if len(rare) > 3 else "") + ".")
    return out


def _count(k: int, word: str) -> str:
    return f"{n(k)} {word}{'' if k == 1 else 's'}"


def _signed(d: int) -> str:
    return "no change" if d == 0 else f"{'+' if d > 0 else '-'}{n(abs(d))}"


def caveat(f: dict) -> str:
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    a, s = f["accessions"], f["separations"]
    vs = f.get("file_versions") or [1]
    first = (f"These are first-report numbers (version 1 of OPM's {mn} files)." if vs == [1] else
             f"These numbers come from version {' and '.join(map(str, vs))} of OPM's {mn} files, a re-issue, not the "
             "first report.")
    out = (f"{first} Each month's file also carries actions from earlier months reported "
           f"late ({n(a['earlier'])} hires and {n(s['earlier'])} departures in {mn}'s), so any month's count keeps "
           "growing in later files.")
    if f["comparable"]:
        out += (f" Comparisons are with {pm}'s first file (v1), at the same stage. Hires and departures count actions "
                "that took effect in each month; the other counts are everything in each month's file.")
    else:
        out += f" The mirror has no first file for {pm}, so there are no comparisons."
    from .facts import repeats_notable
    if repeats_notable(f):
        r = f["repeats"]
        out += (f" {n(r['accessions'])} hire rows and {n(r['separations'])} departure rows in {mn}'s file are "
                f"identical in every column to rows in {pm}'s; the files have no person identifier, so some may be "
                "the same action listed twice.")
    return out


def files_line(f: dict, paths: dict, issue: dict | None) -> str:
    links = [f"[accessions]({data.file_url(paths['accessions'])})",
             f"[separations]({data.file_url(paths['separations'])})"]
    if paths.get("employment"):
        links.append(f"[employment]({data.file_url(paths['employment'])})")
    out = f"**The files:** {and_list(links)} on Hugging Face"
    if issue:
        out += f"; the pipeline's [release note (issue #{issue['number']})]({issue['url']})"
    else:
        out += f"; the pipeline's [release notes]({data.ISSUE_LIST_URL})"
    return out + "."


def unusual(f: dict) -> str | None:
    """At most one short sentence, only when this month's files are unusual; the standing caveats (first reports,
    late reporting, same-stage comparisons) are on the methods page."""
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    if (f.get("file_versions") or [1]) != [1]:
        return f"These numbers come from a re-issue of OPM's {mn} files, not the first report."
    from .facts import repeats_notable
    if repeats_notable(f):
        return (f"Some {mn} rows repeat {pm} rows exactly; they are left out of the counts above."
                if f.get("repeats_excluded") else f"Some {mn} rows repeat {pm} rows exactly.")
    return None


def body(f: dict, paths: dict, issue: dict | None, opening: dict | None = None) -> str:
    """opening: {"lead", "bullets"} written by the model and already checked, or None for the code-only email.
    paths and issue are kept for the caller's records; the email links the data from the methods page."""
    top = opening["lead"] if opening else lead(f)
    items = opening["bullets"] if opening else bullets(f)
    out = [top, ""] + [f"- {b}" for b in items] + [""]
    note = unusual(f)
    if note:
        out += [note, ""]
    out.append(("Written with Claude. " if opening else "") + footer())
    return "\n".join(out) + "\n"
