"""The email, in Markdown, from facts.compute(). Every number is read from the facts dict; no arithmetic here
except the sum of the separation categories not listed by name (shown as "N in other categories")."""
from __future__ import annotations

import re

from topic_mail import footer, how_url

from . import data
from .facts import TEXT
from .facts import label as facts_label
from .methods import REPO, SLUG

T = TEXT   # every word of the email: the text: section of config/opm.yaml
PLURAL = {words[0]: tuple(words) for words in T["separation_types"].values()}   # label -> (singular, plural)
SHOW = 3        # items of each kind in the data quirks section; the rest are counted
RARE_SHOW = 3   # series named in the first-hires bullet; the rest are counted ("and N more series")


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


MILITARY = {"Army", "Navy", "Air Force"}


def the(agency: str) -> str:
    """An agency's name as it reads in a sentence, one style for every department: 'Department of Interior' -> 'the
    Interior Department', 'Department of Health and Human Services' -> 'the Health and Human Services Department',
    'Department of the Army' -> 'the Army'. Other names keep OPM's wording, with "the" in front: 'Social Security
    Administration' -> 'the Social Security Administration'."""
    a = " ".join(agency.split())
    if a.lower().startswith("the "):
        return a
    m = re.fullmatch(r"Department of (?:the )?(.+)", a)
    if m and m.group(1) in MILITARY:
        return f"the {m.group(1)}"
    if m:
        return f"the {m.group(1)} Department"
    return f"the {a}"


def series_name(s: str) -> str:
    """'Biology (0401)' -> 'Biology': series codes stay out of the text."""
    return re.sub(r"\s*\(\d{4}\)$", "", s)


SUBJECT_MAX_CHARS = 70   # as federal-ja-documents' subjects
# Words a shortened name should not end on (federal-ja-documents render._DANGLING).
_DANGLING = frozenset("a an and or of the for on in to at by with under after from as its their while amid up down".split())


def shorten(s: str, k: int) -> str:
    """s cut at a word boundary to at most k characters, ending in an ellipsis, without a dangling small word or
    punctuation at the cut (federal-ja-documents render._shorten)."""
    if len(s) <= k:
        return s
    words = s[: k - 1].rsplit(" ", 1)[0].split(" ")
    while len(words) > 1 and (words[-1].lower().strip(",;:-") in _DANGLING or not words[-1].strip(",;:-")):
        words.pop()
    return " ".join(words).rstrip(",;:-–— ") + "…"


def subject(f: dict) -> str:
    """'<tag>: deferred resignations up 1,096' (2026-11-30): the tag and the code-written lead's change in a few
    words, with the lead's one number; no date or month. An agency change that does not fit SUBJECT_MAX_CHARS puts
    the agency first without "the" ('Treasury Department hires up 521'), then also without "Department" ('Health and
    Human Services hires up 527'), then cuts its name at a word, so the number stays. No lead: subject_no_lead."""
    k, _, a, b = _lead_pick(f)
    if k is None:
        return T["subject_no_lead"].format(tag=T["tag"])
    sm = T["subject_measures"]
    words = {"tag": T["tag"], "direction": T["up"] if a > b else T["down"], "diff": n(abs(a - b))}
    kind = {"in_month_hires": "hires_in_month", "in_month_departures": "departures_in_month",
            "drp": "deferred_resignations", "rif": "reductions_in_force"}.get(k)
    if kind:
        return T["subject"].format(what=sm[kind], **words)
    i = int(re.sub(r"\D", "", k))
    hires = k.startswith("rise_hires")
    agency = (f["agencies"]["accessions_up" if hires else "separations_up"])[i]["agency"]
    s = T["subject"].format(what=sm["hires_at" if hires else "departures_at"].format(agency=the(agency)), **words)
    if len(s) <= SUBJECT_MAX_CHARS:
        return s
    name = the(agency)[4:] if the(agency).startswith("the ") else the(agency)
    compact = sm["hires_at_compact" if hires else "departures_at_compact"]
    for name in dict.fromkeys((name, re.sub(r" Department$", "", name))):   # then without the() style's "Department"
        s = T["subject"].format(what=compact.format(agency=name), **words)
        if len(s) <= SUBJECT_MAX_CHARS:
            return s
    room = SUBJECT_MAX_CHARS - (len(s) - len(name))
    return T["subject"].format(what=compact.format(agency=shorten(name, max(room, 2))), **words)


LEAD_MIN_DIFF = 100   # a lead change must move at least this many people (no "RIFs tripled, 2 to 6")
LEAD_MIN_BASE = 20    # and start from at least this many, so the ratio means something


def _measures(f: dict) -> list[tuple[str, str, int, int]]:
    """(key, phrase, now, before) for the lead: same-stage counts in both months. The key names the bullet that
    shows the same change, so the bullet can leave it out (lead_key)."""
    ms = T["measures"]
    out = [("in_month_hires", ms["hires_in_month"], f["accessions"]["in_month"], f["accessions"]["prev_in_month"]),
           ("in_month_departures", ms["departures_in_month"], f["separations"]["in_month"], f["separations"]["prev_in_month"])]
    drp = f.get("drp")
    if drp and "prev_total" in drp:
        out.append(("drp", ms["deferred_resignations"], drp["total"], drp["prev_total"]))
    if "prev_total" in f["rif"]:
        out.append(("rif", ms["reductions_in_force"], f["rif"]["total"], f["rif"]["prev_total"]))
    for i, x in enumerate(f["agencies"].get("accessions_up") or []):
        out.append((f"rise_hires{i}", ms["hires_at"].format(agency=the(x["agency"])), x["n"], x["prev"]))
    for i, x in enumerate(f["agencies"].get("separations_up") or []):
        out.append((f"rise_departures{i}", ms["departures_at"].format(agency=the(x["agency"])), x["n"], x["prev"]))
    return out


def lead_key(f: dict) -> str | None:
    """The key of the change the code-written lead names, or None (no comparison, no large change)."""
    return _lead_pick(f)[0]


def lead(f: dict) -> str:
    """The largest relative change, among changes of at least LEAD_MIN_DIFF people from at least LEAD_MIN_BASE."""
    return _lead(f)[1]


def lead_names_a_change(f: dict) -> bool:
    """True when the code-written lead names one change (not "no comparisons" or "no large changes")."""
    return _lead(f)[0] == "lead"


def _lead_pick(f: dict) -> tuple[str | None, str | None, int, int]:
    """(key, phrase, now, before) of the largest relative change that qualifies, or Nones."""
    if not f["comparable"]:
        return None, None, 0, 0
    cands = [(max(a, b) / min(a, b), k, ph, a, b) for k, ph, a, b in _measures(f)
             if min(a, b) >= LEAD_MIN_BASE and abs(a - b) >= LEAD_MIN_DIFF]
    if not cands:
        return None, None, 0, 0
    _, k, ph, a, b = max(cands, key=lambda c: c[0])
    return k, ph, a, b


def _lead(f: dict) -> tuple[str, str]:
    """(the text key used, the lead)."""
    m, pm = data.month_label(f["month"]), data.month_name(f["prev_month"])
    if not f["comparable"]:
        return "lead_no_comparison", T["lead_no_comparison"].format(month=m, prev=pm)
    k, ph, a, b = _lead_pick(f)
    if k is None:
        return "lead_no_large_change", T["lead_no_large_change"].format(month=m, prev=pm)
    return "lead", T["lead"].format(month=m, what=ph, diff=n(abs(a - b)), direction=T["up"] if a > b else T["down"],
                                    prev=pm)


def _move(cur: int, prev: int, pm: str) -> str:
    d = cur - prev
    return T["move_none"].format(prev=pm) if d == 0 else T["move"].format(direction=T["up"] if d > 0 else T["down"],
                                                                          n=n(abs(d)), prev=pm)


def bullets(f: dict, skip: str | None = None) -> list[str]:
    """Changes from the previous month's first report; standing facts (who is biggest, how people usually leave)
    only when they changed. skip: the lead's key (lead_key); that bullet keeps its count but not the change the lead
    already gives, so no number is said twice."""
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    a, s = f["accessions"], f["separations"]
    out = []
    if f["comparable"]:
        out += [T["hires"].format(n=n(a["in_month"]), month=mn, move=_move(a["in_month"], a["prev_in_month"], pm))
                if skip != "in_month_hires" else T["hires_no_comparison"].format(n=n(a["in_month"]), month=mn),
                T["departures"].format(n=n(s["in_month"]), month=mn, move=_move(s["in_month"], s["prev_in_month"], pm))
                if skip != "in_month_departures" else T["departures_no_comparison"].format(n=n(s["in_month"]), month=mn)]
    else:
        out += [T["hires_no_comparison"].format(n=n(a["in_month"]), month=mn),
                T["departures_no_comparison"].format(n=n(s["in_month"]), month=mn)]
    ag = f["agencies"]
    if ag.get("accessions_up"):
        x = ag["accessions_up"][0]
        out.append(T["rise_hires" if skip != "rise_hires0" else "rise_hires_lead"].format(
            agency=the(x["agency"]), diff=n(x["diff"]), n=n(x["n"])))
    if ag.get("separations_up"):
        x = ag["separations_up"][0]
        out.append(T["rise_departures" if skip != "rise_departures0" else "rise_departures_lead"].format(
            agency=the(x["agency"]), diff=n(x["diff"]), n=n(x["n"])))
    for k, prevk, tmpl in (("most_accessions", "prev_most_accessions", T["most_hires"]),
                           ("most_separations", "prev_most_separations", T["most_departures"])):
        cur, prev = ag[k][:1], ag.get(prevk) or []
        if cur and prev and cur[0]["agency_code"] != prev[0]["agency_code"]:
            out.append(tmpl.format(agency=the(cur[0]["agency"]), n=n(cur[0]["n"]), prev_agency=the(prev[0]["agency"]),
                                   prev=pm))
    types = f["separation_types"]
    if types and f.get("prev_top_separation_type") and types[0]["label"] != f["prev_top_separation_type"]:
        out.append(T["how_people_left"].format(now=PLURAL.get(types[0]["label"], (0, types[0]["label"]))[1], n=n(types[0]["n"]),
                   before=PLURAL.get(f["prev_top_separation_type"], (0, f["prev_top_separation_type"]))[1]))
    drp = f.get("drp")
    if drp and (drp["total"] or drp.get("prev_total")):
        b = T["deferred_resignations"].format(n=n(drp["total"]))
        if "prev_total" in drp and skip != "drp":
            b += T["change"].format(move=_move(drp["total"], drp["prev_total"], pm))
        if drp["total"] and drp["top"]:
            b += T["deferred_top"].format(agency=the(drp["top"][0]["agency"]), n=n(drp["top"][0]["n"]))   # largest, not a majority
        out.append(b + ".")
    rif = f["rif"]
    if rif["total"] or rif.get("prev_total"):
        b = T["reductions_in_force"].format(n=n(rif["total"]))
        if "prev_total" in rif and skip != "rif":
            b += T["change"].format(move=_move(rif["total"], rif["prev_total"], pm))
        b += "."
        top = rif.get("largest")
        if top and rif["total"]:
            b += (T["rif_most"] if top["n"] * 2 > rif["total"] else T["rif_largest"]).format(agency=the(top["agency"]),
                                                                                            n=n(top["n"]))
        out.append(b)
    emp = f.get("employment")
    if emp:
        b = T["headcount"].format(n=n(emp["total"]))
        if "prev_total" in emp:
            b += T["change"].format(move=_move(emp["total"], emp["prev_total"], pm))
        out.append(b + ".")
    tech = []
    for t in f["tech"]:
        if f["comparable"]:
            tech.append(T["tech_line"].format(series=series_name(t["series"]), hires=_hires(t["accessions"]),
                                              hires_change=_signed(t["accessions"] - t["prev_accessions"]),
                                              departures=_departures(t["separations"]),
                                              departures_change=_signed(t["separations"] - t["prev_separations"])))
        else:
            tech.append(T["tech_line_no_comparison"].format(series=series_name(t["series"]), hires=_hires(t["accessions"]),
                                                            departures=_departures(t["separations"])))
    if tech:
        out.append(T["tech"] + "".join(f"\n  - {x[:1].upper()}{x[1:]}" for x in tech))   # one short sub-line per series
    rare = f.get("rare_series") or []
    if rare:
        items = [T["rare_item"].format(series=r["series"], agencies=and_list([the(x) for x in r["agencies"]])) for r in rare[:RARE_SHOW]]
        out.append(T["rare"].format(months=rare[0]["months_checked"], items=and_list(items))
                   + (T["rare_more"].format(n=len(rare) - len(items)) if len(rare) > len(items) else "") + ".")
    return out


def pct(x: float) -> str:
    return f"{x:.1%}"


def short_label(s: str) -> str:
    """OPM's long category label cut at its first ' - ' or '. ' and in plain case: 'TENURE GROUP 1 - CAREER OR ...' ->
    'Tenure Group 1'; 'SUBGROUP 1. COMPETITIVE SERVICE - ...' -> 'Subgroup 1'."""
    return facts_label(re.split(r" - |\. ", s.strip(), maxsplit=1)[0].rstrip(".")) or "(blank)"


def _labels(items: list[dict], total: int) -> str:
    return and_list([short_label(x["label"]) for x in items]
                    + ([T["quirk_label_more"].format(n=total - len(items))] if total > len(items) else []))


def quirk_bullets(f: dict) -> list[str]:
    """One bullet per oddity quirks.compare() found in the employment file, most important kinds first; none when the
    file looks like last month's. Every number is read from f["quirks"]."""
    q = f.get("quirks")
    if not q:
        return []
    pm = data.month_name(f["prev_month"])
    out = []
    if q["invalid"]:   # one bullet: appointment type and tenure, for one, are the same problem
        items = [T["quirk_invalid_item"].format(column=x["column"].replace("_", " "), n=n(x["n"]), share=pct(x["share"]),
                                                prev_n=n(x["prev_n"])) for x in q["invalid"][:SHOW]]
        items += [T["quirk_label_more"].format(n=len(q["invalid"]) - SHOW)] if len(q["invalid"]) > SHOW else []
        out.append(T["quirk_invalid"].format(items=and_list(items), prev=pm))
    for x in q["invalid_units"][:SHOW]:
        out.append(T["quirk_invalid_unit"].format(agency=the(facts_label(x["agency"])), n=n(x["n"]), code=x["unit_code"],
                                                  prev_n=n(x["prev_n"]), prev=pm))
    for x in q["vocab"][:SHOW]:
        words = {"column": x["column"].replace("_", " "), "prev": pm}
        if x["gone"]:
            words.update(gone=_labels(x["gone"], x["n_gone"]), gone_n=n(x["gone_rows"]))
        if x["new"]:
            words.update(new=_labels(x["new"], x["n_new"]), new_n=n(x["new_rows"]))
        out.append(T["quirk_vocab_both" if x["gone"] and x["new"] else "quirk_vocab_gone" if x["gone"] else "quirk_vocab_new"].format(**words))
    for g in q["swings"][:SHOW]:
        agency = the(facts_label(g["agency"]))
        if g["recoded"]:
            moves = and_list([T["quirk_move"].format(unit=facts_label(u["unit"]), change=T["up"] if u["diff"] > 0 else T["down"],
                                                     prev=n(u["prev"]), n=n(u["n"])) for u in g["units"]])
            out.append(T["quirk_swing_recoded"].format(agency=agency, moves=moves))
        else:
            u = g["units"][0]
            out.append(T["quirk_swing_single"].format(unit=facts_label(u["unit"]), agency=agency, prev=n(u["prev"]), n=n(u["n"])))
    for x in q["dups"][:SHOW]:
        out.append(T["quirk_dup"].format(share=pct(x["share"]), unit=facts_label(x["unit"]), agency=the(facts_label(x["agency"])),
                                         prev_share=pct(x["prev_share"]), prev=pm))
    hidden = sum(max(len(q[k]) - SHOW, 0) for k in ("invalid_units", "vocab", "swings", "dups"))
    return out + ([T["quirk_more"].format(n=n(hidden))] if hidden else [])


def _hires(k: int) -> str:
    return (T["hire_one"] if k == 1 else T["hire_many"]).format(n=n(k))


def _departures(k: int) -> str:
    return (T["departure_one"] if k == 1 else T["departure_many"]).format(n=n(k))


def _signed(d: int) -> str:
    return T["no_change"] if d == 0 else f"{'+' if d > 0 else '-'}{n(abs(d))}"


def late_line(f: dict) -> str:
    """The one line on late reporting printed under the bullets of every email (words: config/opm.yaml)."""
    return T["late_line"].format(month=data.month_name(f["month"]))


def caveat(f: dict) -> str:
    """Background for the Claude opening (opening.model_facts): what stage these numbers are at and how many came in
    late. Not printed; the email prints late_line()."""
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
    from .facts import repeats_alarm
    if repeats_alarm(f):
        r = f["repeats"]
        out += (f" {n(r['accessions'])} hire rows and {n(r['separations'])} departure rows in {mn}'s file are "
                f"identical in every column to rows in {pm}'s; the files have no person identifier, so some may be "
                "the same action listed twice.")
    return out


def unusual(f: dict) -> str | None:
    """At most one short sentence, only when this month's files are unusual; the standing caveats (first reports,
    late reporting, same-stage comparisons) are on the methods page."""
    mn, pm = data.month_name(f["month"]), data.month_name(f["prev_month"])
    from .facts import repeats_alarm
    kinds = repeats_alarm(f)
    if kinds:   # a processing-error scale repeat of last month's file (facts.repeats_alarm, config/opm.yaml)
        which = and_list([T["repeat_kinds"][k] for k in kinds])
        nums = and_list([about(f["repeats"][k]) for k in kinds])
        return (T["repeat_many"] if len(kinds) > 1 else T["repeat_one"]).format(month=mn, kinds=which, nums=nums, prev=pm)
    if (f.get("file_versions") or [1]) != [1]:
        return T["reissue"].format(month=mn)
    return None


def about(k: int) -> str:
    """12,345 -> '12,000'; two significant figures, for 'about N rows'."""
    if k < 100:
        return n(k)
    p = 10 ** (len(str(k)) - 2)
    return n(round(k / p) * p)


def body(f: dict, paths: dict, issue: dict | None, opening: dict | None = None) -> str:
    """opening: {"lead", "bullets"} written by the model and already checked, or None for the code-only email.
    paths and issue are kept for the caller's records; the email links the data from the methods page."""
    top = opening["lead"] if opening else lead(f)
    items = opening["bullets"] if opening else bullets(f, skip=lead_key(f))
    # A monthly data release, not a list of items: the code lead is the month's biggest change, so it goes under
    # "Biggest change" (no heading when the lead only says there is none, or no comparison). Claude's lead is its
    # pick of the single most interesting thing, so it goes under "Top item". The bullets are the month's standing
    # numbers, the same rows every month, so the row the lead draws on stays in them; their own heading keeps them
    # from reading as part of the lead.
    H = T["headings"]
    head = H["top_written"] if opening else (H["biggest_change"] if lead_names_a_change(f) else None)
    out = ([f"## {head}", ""] if head else []) + [top, ""]
    out += [f"## {H['more_written'] if opening else H['numbers']}", ""]
    out += [f"- {b}" for b in items] + ["", T["transfers_line"], "", late_line(f), ""]
    quirks = quirk_bullets(f)
    if quirks:   # only when the employment file has something odd; a heading and one line before the bullets
        out += [f"## {H['quirks']}", "", T["quirks_intro"].format(month=data.month_label(f["month"]), prev=data.month_name(f["prev_month"])), ""]
        out += [f"- {b}" for b in quirks] + [""]
    note = unusual(f)
    if note:
        out += [note, ""]
    out.append(footer(how_url(SLUG), REPO, claude=bool(opening)))   # "Written with Claude." only with the opening
    return "\n".join(out) + "\n"
