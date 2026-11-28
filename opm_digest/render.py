"""The email, in Markdown, from facts.compute(). Every number is read from the facts dict; no arithmetic here
except the sum of the separation categories not listed by name (shown as "N in other categories")."""
from __future__ import annotations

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
CLAUDE_NOTE = ("The opening and bullets were written by Claude, an AI model, from figures computed in code; code "
               "checked every number and name against those figures before sending.")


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


def the(agency: str) -> str:
    """'Department of State' -> 'the Department of State'; 'Social Security Administration' -> 'the Social...';
    names that read without an article (NASA-style acronyms) are rare in OPM's labels, so always add it."""
    return agency if agency.lower().startswith("the ") else f"the {agency}"


def subject(f: dict) -> str:
    m = data.month_label(f["month"])
    return f"OPM's {m} workforce data is out"


def lead(f: dict) -> str:
    m, mn = data.month_label(f["month"]), data.month_name(f["month"])
    a, s = f["accessions"], f["separations"]
    return f"OPM's {m} data is out: {n(a['in_month'])} hires took effect in {mn}."


def bullets(f: dict) -> list[str]:
    pm = data.month_name(f["prev_month"])
    out = []
    types = f["separation_types"]
    shown = [noun(t["n"], t["label"]) for t in types[:SHOW_TYPES]]
    rest = sum(t["n"] for t in types[SHOW_TYPES:])
    if rest:
        shown.append(f"{n(rest)} in other categories")
    b = f"**How people left:** {and_list(shown)}."
    drp = f.get("drp")
    if drp and drp["total"]:
        b += f" {n(drp['total'])} departures are marked as deferred resignations"
        top = drp["top"][0]
        b += f"; {n(top['n'])} of them at {the(top['agency'])}."
    out.append(b)

    ag = f["agencies"]
    fmt = lambda xs: and_list([f"{the(x['agency'])} ({n(x['n'])})" for x in xs])  # noqa: E731
    out.append(f"**Agencies:** most hires at {fmt(ag['most_accessions'])}; most departures at "
               f"{fmt(ag['most_separations'])}.")
    rif = f["rif"]
    if rif["total"]:
        top = rif["largest"]
        where = (the(top["agency"]) if top["subelement"].lower() == top["agency"].lower()
                 else f"{the(top['subelement'])} ({top['agency']})")
        b = (f"**Reductions in force:** {n(rif['total'])} in the file, the most ({n(top['n'])}) at {where}, "
             f"effective {span(top['effective'])}.")
        rep = top.get("repeated_from_prev", 0)
        if rep and rep == top["n"]:
            b += f" All {n(rep)} of those rows also appear, identical in every column, in {pm}'s file."
        elif rep:
            b += f" {n(rep)} of those rows also appear, identical in every column, in {pm}'s file."
        out.append(b)

    tech = "; ".join(f"{t['series']}: {n(t['accessions'])} hires, {n(t['separations'])} departures" for t in f["tech"])
    b = f"**Tech jobs:** {tech}."
    rare = f.get("rare_series") or []
    if rare:
        since = data.month_label(rare[0]["since"])
        items = [f"{r['series']} ({r['series_code']}; {n(r['n'])} at {and_list([the(x) for x in r['agencies']])})"
                 for r in rare[:3]]
        b += (f" First hires in at least {rare[0]['months_checked']} months' files ({since} on): {and_list(items)}"
              + (f", and {len(rare) - 3} more series" if len(rare) > 3 else "") + ".")
    out.append(b)

    return out


def _move(cur: int, prev: int, pm: str) -> str:
    d = cur - prev
    return f"the same as {pm}" if d == 0 else f"{'up' if d > 0 else 'down'} {n(abs(d))} from {pm}"


def changes(f: dict) -> list[str]:
    """Code-written comparisons with the previous month's first report, same stage. Empty when not comparable."""
    if not f["comparable"]:
        return []
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    a, s = f["accessions"], f["separations"]
    out = [f"**Hires:** {n(a['in_month'])} took effect in {mn}, {_move(a['in_month'], a['prev_in_month'], pm)}.",
           f"**Departures:** {n(s['in_month'])} took effect in {mn}, {_move(s['in_month'], s['prev_in_month'], pm)}."]
    ag = f["agencies"]
    if ag.get("accessions_up"):
        x = ag["accessions_up"][0]
        out.append(f"**Biggest rise in hires:** {the(x['agency'])}, up {n(x['diff'])} to {n(x['n'])} in the file.")
    if ag.get("separations_up"):
        x = ag["separations_up"][0]
        out.append(f"**Biggest rise in departures:** {the(x['agency'])}, up {n(x['diff'])} to {n(x['n'])} in the file.")
    drp = f.get("drp")
    if drp and "prev_total" in drp and (drp["total"] or drp["prev_total"]):
        out.append(f"**Deferred resignations:** {n(drp['total'])} in the file, {_move(drp['total'], drp['prev_total'], pm)}.")
    rif = f["rif"]
    if "prev_total" in rif and (rif["total"] or rif["prev_total"]):
        out.append(f"**Reductions in force:** {n(rif['total'])} in the file, {_move(rif['total'], rif['prev_total'], pm)}.")
    emp = f.get("employment")
    if emp and "prev_total" in emp:
        out.append(f"**Headcount:** {n(emp['total'])} employees, {_move(emp['total'], emp['prev_total'], pm)}.")
    return out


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
        out += f" Comparisons are with {pm}'s first file (v1), at the same stage."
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


def body(f: dict, paths: dict, issue: dict | None, opening: dict | None = None) -> str:
    """opening: {"lead", "bullets"} written by the model and already checked, or None for the code-only email."""
    top = opening["lead"] if opening else lead(f)
    items = opening["bullets"] if opening else bullets(f)
    out = [top, ""] + [f"- {b}" for b in items] + [""]
    ch = changes(f)
    if ch:
        out += [f"**Since {data.month_name(f['prev_month'])}** (computed in code):", ""] + [f"- {c}" for c in ch] + [""]
    out += [f"*{caveat(f)}*", "", files_line(f, paths, issue), ""]
    if opening:
        out += [f"*{CLAUDE_NOTE}*", ""]
    out.append(f"*{footer()}*")
    return "\n".join(out) + "\n"
