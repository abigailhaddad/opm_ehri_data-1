"""A written lead and bullets for the month, checked in code before use (pattern: tracker-weekly's opening.py).

Code computes the facts (facts.compute); Claude writes a one- or two-sentence lead and 3-6 bullets from them and
nothing else. The text is used only if every check passes; otherwise Claude is asked once to fix the problems, and
if the rewrite still fails the email goes with the code-written lead and bullets (render.lead / render.bullets).

Checks:
- every number is one the code computed (no percentages, no new differences);
- a "from X to Y" pair is a (before, after) pair the code computed, and a change written with a direction word
  (rose, fell, more, fewer...) has the right sign;
- a file total (all actions in the file) is described as the file's, never as the month's;
- every capitalized word appears in the facts, apart from a short list (month names, OPM...); every
  "Department of ..." style name appears whole in the facts;
- nothing that contradicts the late-reporting caveat: no "final", "complete", "record", "highest", "ever",
  no comparisons with a year earlier;
- no prose about its inputs, no hype, no advice, no he/she, no exclamation marks, no Markdown beyond a bold label.
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel

from . import data, llm, render
from .facts import numbers_in

ALLOWED_CAPS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                "November", "December", "OPM", "OPM's", "Of", "The", "A", "An", "In", "At", "By", "On", "Most", "First",
                "Hires", "Departures", "Agencies", "Agency", "Federal", "Tech", "IT", "Headcount", "How", "People",
                "Biggest", "Reductions", "Reduction", "Force", "Deferred", "Resignations", "Resignation", "Jobs",
                "Retirements", "Quits", "Transfers", "Late", "Repeated", "Rows", "Employment", "Separations",
                "Accessions", "Another", "All", "And", "But", "Both", "Among", "Across", "Data", "Science", "Computer",
                "Management", "Information", "Technology", "Series", "Rare", "New", "Fewer", "More", "Each", "Over",
                "Departments", "Department", "Overall", "Some", "Several", "Only", "Two", "Three", "Four", "Five",
                "This", "That", "These", "Those", "There", "It", "Its", "Their", "They", "For", "With", "From", "As",
                "Under", "Including", "Separately", "Meanwhile", "Also", "Nearly", "About", "Roughly", "Just"}
CONTRADICTS = re.compile(r"\b(final|finali[sz]ed|complete(?:ly)?|full count|record|all-time|highest|lowest|ever|"
                         r"year[- ]over[- ]year|a year (?:earlier|ago|before)|last year|previous year|annual|"
                         r"so far this year|trend|surg\w*|plung\w*|soar\w*|exodus|wave)\b", re.I)
HYPE = re.compile(r"\b(significant(?:ly)?|major|notabl[ey]|key|landmark|sweeping|historic|dramatic(?:ally)?|"
                  r"crucial|critical|important(?:ly)?|striking(?:ly)?|unprecedented|massive|huge|staggering|"
                  r"remarkabl[ey]|sharp(?:ly)?|steep(?:ly)?|alarming(?:ly)?|worrying)\b", re.I)
ADVICE = re.compile(r"\b(you|your|readers?|subscribers?|should|worth (?:watching|noting|following)|keep an eye|"
                    r"stay tuned|watch for|look out|note that)\b", re.I)
GENDERED = re.compile(r"\b(?:he|she|him|her|his|hers)\b", re.I)
UP = re.compile(r"\b(rose|rising|risen|increase[sd]?|up|more|higher|grew|gain(?:ed)?|added|jump(?:ed)?|climb(?:ed)?)\b",
                re.I)
DOWN = re.compile(r"\b(fell|falling|fallen|decrease[sd]?|down|fewer|lower|dropp?(?:ed)?|declin(?:e|ed)|shr[aiu]nk|"
                  r"less|lost)\b", re.I)
ORG = re.compile(r"\b((?:Department|Bureau|Office|Administration|Agency|Service|Commission|Corporation|Board|"
                 r"Institutes?|Centers?)\s+(?:of|for)\s+(?:the\s+)?(?:U\.S\.\s+)?[A-Z][\w'’-]*(?:\s+(?:and|of|the|for|[A-Z][\w'’-]*))*)")
SENTENCE_START_OK = {"a", "an", "the", "of", "in", "at", "by", "on", "most", "first", "another", "all", "and", "but",
                     "both", "among", "across", "each", "over", "overall", "some", "several", "only", "this", "that",
                     "these", "those", "there", "it", "its", "their", "they", "for", "with", "from", "as", "under",
                     "including", "separately", "meanwhile", "also", "nearly", "about", "roughly", "just", "two",
                     "three", "four", "five", "fewer", "more", "compared", "against", "hires", "departures", "together",
                     "while", "after", "before", "since", "still", "within", "outside", "beyond", "elsewhere"}


LABEL_WORDS = {"hiring", "unusual", "largest", "fewer", "departures", "hires", "quits", "retirements", "deferred",
               "reductions", "tech", "headcount", "biggest", "agencies", "how", "rare", "repeated", "net", "losses",
               "gains", "transfers", "top", "leaving", "joining", "where", "who", "what", "smaller", "bigger",
               "growth", "drop", "rise", "staffing", "workforce", "occupations", "jobs", "late"}


# ── facts for the model ───────────────────────────────────────────────────

def model_facts(f: dict) -> dict:
    """The facts, with readable names and the differences the model may use already computed."""
    m, pm = data.month_label(f["month"]), data.month_label(f["prev_month"])
    out = {"release_month": m, "previous_month": pm,
           "what_a_file_holds": (f"{m}'s file lists every action OPM received for {m}, including actions that took "
                                 "effect in earlier months and were reported late."),
           "late_reporting_line_printed_below_your_text": render.late_line(f),
           "about_these_numbers_not_printed": render.caveat(f)}
    for k, who in (("accessions", "people hired by federal agencies (OPM's new-hire categories; transfers in from "
                                  "other agencies are left out)"),
                   ("separations", "people leaving federal agencies (transfers out to other agencies are left out)")):
        x = f[k]
        d = {"what": who, "total_in_file": x["total"], f"took_effect_in_{data.month_name(f['month'])}": x["in_month"],
             "took_effect_earlier_reported_late": x["earlier"]}
        if f["comparable"]:
            d[f"{data.month_name(f['prev_month'])}_first_file"] = {
                "total_in_file": x["prev_total"],
                f"took_effect_in_{data.month_name(f['prev_month'])}": x["prev_in_month"]}
            d["change_in_file_total"] = x["total"] - x["prev_total"]
            d["change_in_took_effect_in_own_month"] = x["in_month"] - x["prev_in_month"]
        out[k] = d
    out["departures_by_type"] = [{"type": t["label"], "n": t["n"]} for t in f["separation_types"]]
    if f.get("transfers"):
        t = f["transfers"]
        out["transfers_between_agencies_not_in_hires_or_departures"] = {
            "in_total_in_file": t["in"], "out_total_in_file": t["out"],
            f"in_took_effect_in_{data.month_name(f['month'])}": t["in_in_month"],
            f"out_took_effect_in_{data.month_name(f['month'])}": t["out_in_month"]}
    if f.get("drp"):
        out["deferred_resignations"] = {k: v for k, v in f["drp"].items() if k != "top"}
        out["deferred_resignations"]["by_agency"] = [{"agency": a["agency"], "n": a["n"]} for a in f["drp"]["top"]]
        if "prev_total" in f["drp"]:
            out["deferred_resignations"]["change"] = f["drp"]["total"] - f["drp"]["prev_total"]
    rif = dict(f["rif"])
    if "largest" in rif:
        rif["largest"] = dict(rif["largest"], effective=[data.month_label(x) for x in rif["largest"]["effective"]])
    out["reductions_in_force"] = rif
    strip = lambda xs: [{k: v for k, v in x.items() if k != "agency_code"} for x in xs]  # noqa: E731
    out["agencies"] = {k: strip(v) for k, v in f["agencies"].items()}
    out["tech_series"] = f["tech"]
    out["first_hire_in_series"] = [dict(r, since=data.month_label(r["since"]),
                                        effective=[data.month_label(x) for x in r["effective"]])
                                   for r in f.get("rare_series") or []]
    if f.get("employment"):
        out["headcount"] = f["employment"]
    if f.get("repeats"):
        out["rows_identical_to_previous_file"] = f["repeats"]
    return out


def facts_text(mf: dict) -> str:
    return json.dumps(mf, indent=1, ensure_ascii=False)


# ── the call ──────────────────────────────────────────────────────────────

class Opening(BaseModel):
    lead: str
    bullets: list[str]


SYSTEM = """You write the text of a monthly email about OPM's new federal workforce data, for reporters,
researchers and federal workers. Your lead and bullets are the whole email apart from what code prints below them:
one line on late reporting (late_reporting_line_printed_below_your_text in the figures, word for word), a
sentence only if the files look unusual (a re-issue, or rows repeated from last month's file), and a footer
linking to how the email is made and its code. No list of figures and no links to the files follow your text.
Say what stands out and why it's interesting.
Readers found earlier versions to be walls of numbers and jargon. Write the way a good reporter would tell a
friend what's new: short, plain, a few facts, almost no numbers.

Write:
- lead: ONE short sentence (at most 25 words) on the single most interesting thing this month, with at most one
  number. Not the file totals; not a list of counts.
- bullets: three to five bullets, each one concrete finding in at most 25 words and at most 2 numbers. Start each
  with a short bold label and a colon, like "**Deferred resignations:** ...". Pick what a reporter would quote:
  how people left, which agencies hired or lost the most, the biggest change from last month, reductions in force,
  tech jobs, a job series hired for the first time in many months. Skip the rest; the files are linked below.

Words:
- Say "hires" and "departures" (or "people hired", "people who left"), never "accessions" or "separations".
- Don't say "first file", "the August file lists" or "file" at all unless you use a total_in_file number. Prefer
  the took_effect_in_<month> numbers: "18,566 hires took effect in August".
- For comparisons, just say "than in July" or "up from July" (both months' numbers are first reports, at the same
  stage; about_these_numbers_not_printed explains this, and the email doesn't repeat it).
- Don't repeat the late-reporting line; it is printed below your text.
- Don't pair a number with its change ("1,640, up 951 from 689"); give one of them.

Rules:
- Use only numbers in the input, written the same way (commas). No percentages. Don't add or subtract numbers
  yourself; use the changes the input gives.
- A file total (total_in_file) is not the month's count: if you use one, write "the September file lists 22,163",
  never "22,163 people were hired in September".
- Never compare with a year earlier; never call a count final, complete, a record, the highest or lowest.
- Rows identical to rows in the previous file: say "identical to rows in August's file" (or the month in the
  input); never call them duplicates, errors or the same people.
- Name agencies exactly as the input does. Don't explain causes (no policies, programs or reasons the input
  doesn't state).
- Plain words. No adjectives of judgment (significant, major, sharp, notable), no advice to the reader, no
  exclamation marks, no he or she, no talk about the input or what it lacks, no Markdown other than the bold
  label at the start of each bullet."""


def _call(ftext: str, redo: dict | None = None, why: list[str] | None = None) -> Opening:
    user = f"This month's figures:\n{ftext}"
    if redo:
        user += ("\n\nYour previous text was:\n" + json.dumps(redo, ensure_ascii=False, indent=1)
                 + "\n\nIt failed these checks; write it again without these problems:\n- " + "\n- ".join(why or []))
    return llm._parse(Opening, SYSTEM, user, effort="high", max_tokens=8000)


# ── checks ────────────────────────────────────────────────────────────────

def count_figures(t: str) -> int:
    """Counts in a text, not counting series codes "(2210)" or the year in "September 2025"."""
    t = re.sub(r"\(\d{4}\)", " ", t)
    t = re.sub(r"\b((?:January|February|March|April|May|June|July|August|September|October|November|December)),?\s+\d{4}\b",
               r"\1", t)
    return len(re.findall(r"\d[\d,]*(?:\.\d+)?", t))


def _sentences(t: str) -> list[str]:
    masked = re.sub(r"\b(U\.S|D\.C|No|Dept)\.", lambda m: m.group(0).replace(".", "\x00"), t)
    return [x.replace("\x00", ".") for x in re.split(r"(?<=[.;?])\s+", masked) if x.strip()]


def _pairs(f: dict) -> set[tuple[int, int]]:
    """(before, after) pairs the code computed."""
    out = set()
    if f["comparable"]:
        for k in ("accessions", "separations"):
            out.add((f[k]["prev_total"], f[k]["total"]))
            out.add((f[k]["prev_in_month"], f[k]["in_month"]))
        for k in ("accessions_up", "separations_up"):
            out |= {(x["prev"], x["n"]) for x in f["agencies"].get(k) or []}
        for t in f["tech"]:
            out.add((t["prev_accessions"], t["accessions"]))
            out.add((t["prev_separations"], t["separations"]))
        if f.get("drp") and "prev_total" in f["drp"]:
            out.add((f["drp"]["prev_total"], f["drp"]["total"]))
        if "prev_total" in f["rif"]:
            out.add((f["rif"]["prev_total"], f["rif"]["total"]))
    if f.get("employment") and "prev_total" in f["employment"]:
        out.add((f["employment"]["prev_total"], f["employment"]["total"]))
    return out


MAX_NUMBERS = 2     # per bullet: walls of counts are what the user found boring
MAX_LEAD_NUMBERS = 1
JARGON = re.compile(r"\b(accessions?|separations?|first (?:file|snapshot)s?)\b", re.I)
DIFF_KEYS = ("diff", "change", "change_in_file_total", "change_in_took_effect_in_own_month")


def _signed_diffs(mf: dict) -> dict[int, set[int]]:
    """abs(change) -> signs, for every change the model is given."""
    out: dict[int, set[int]] = {}

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, int) and not isinstance(o, bool) and key in DIFF_KEYS:
            if o:
                out.setdefault(abs(o), set()).add(1 if o > 0 else -1)
    walk(mf)
    return out


def _plain_numbers(mf: dict) -> set[int]:
    """Every integer in the facts that is not a change."""
    out: set[int] = set()

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, int) and not isinstance(o, bool) and key not in DIFF_KEYS:
            out.add(abs(o))
    walk(mf)
    return out


def problems(op: Opening, f: dict) -> list[str]:
    mf = model_facts(f)
    ftext = facts_text(mf)
    allowed_nums = numbers_in(mf) | llm.numbers(ftext)
    fwords = set(re.findall(r"[A-Za-z][A-Za-z'’.]*", ftext))
    fnorm = llm.norm(ftext)
    out = []
    lead, bullets = op.lead.strip(), [b.strip() for b in op.bullets]
    if not lead:
        out.append("empty lead")
    if not 3 <= len(bullets) <= 5:
        out.append(f"{len(bullets)} bullets; write 3 to 5")
    if len(_sentences(lead)) > 1 or len(lead.split()) > 25:
        out.append("lead too long (one sentence, at most 25 words)")
    if (k := count_figures(lead)) > MAX_LEAD_NUMBERS:
        out.append(f"lead has {k} figures; use at most {MAX_LEAD_NUMBERS}")
    for b in bullets:
        if len(b.split()) > 30:
            out.append(f"bullet too long (over 30 words): {b[:60]!r}")
        if not re.match(r"^\*\*[^*]{2,40}:\*\* \S", b):
            out.append(f"bullet must start with a bold label and colon: {b[:40]!r}")
    file_totals = {f[k]["total"] for k in ("accessions", "separations")}
    file_totals |= {v for k, v in (f.get("file_rows") or {}).items() if not k.startswith("prev_")}
    month = data.month_name(f["month"])
    diffs = _signed_diffs(mf)
    plain = _plain_numbers(mf)
    pairs = _pairs(f)
    for b in bullets:          # the bold label is checked like the text: names in the figures, no numbers
        lab = re.match(r"^\*\*([^*]+):\*\*", b)
        if lab:
            if llm.numbers(lab.group(1)):
                out.append(f"number in a label: {lab.group(1)!r}")
            for w in re.findall(r"[A-Za-z][A-Za-z'’.]*", lab.group(1))[1:]:
                w2 = re.sub(r"['’]s$", "", w)
                if w2[0].isupper() and w2 not in fwords and w2 not in ALLOWED_CAPS:
                    out.append(f"name in a label not in the figures: {w2!r}")
            first_word = re.findall(r"[A-Za-z][A-Za-z'’.]*", lab.group(1))[:1]
            if first_word and first_word[0][0].isupper() and first_word[0] not in fwords | ALLOWED_CAPS \
                    and first_word[0].lower() not in {x.lower() for x in fwords} | SENTENCE_START_OK | LABEL_WORDS:
                out.append(f"name in a label not in the figures: {first_word[0]!r}")
    for t in [lead] + bullets:
        body = re.sub(r"^\*\*[^*]+:\*\*\s*", "", t)
        if "!" in body:
            out.append("exclamation mark")
        if re.search(r"[#\[\]`_]|\*", body):
            out.append(f"Markdown beyond the bold label: {t[:50]!r}")
        if "%" in body or re.search(r"\bper ?cent\b", body, re.I):
            out.append("percentage (none are computed)")
        for rx, what in ((llm.META, "prose about the input"), (HYPE, "judgment word"), (ADVICE, "advice"),
                         (CONTRADICTS, "contradicts the late-reporting caveat or adds a claim the code didn't make")):
            if m := rx.search(body):
                out.append(f"{what}: {m.group(0)!r}")
        if m := JARGON.search(t):
            out.append(f"jargon (say hires/departures, not file talk): {m.group(0)!r}")
        if m := GENDERED.search(body):
            out.append(f"gendered pronoun: {m.group(0)!r}")
        if extra := llm.numbers(body) - allowed_nums:
            out.append(f"numbers not computed by the code: {sorted(extra)}")
        for m in re.finditer(r"\bfrom ([\d,]+) to ([\d,]+)|\bto ([\d,]+) from ([\d,]+)", body):
            a, b = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
            if (int(a.replace(",", "")), int(b.replace(",", ""))) not in pairs:
                out.append(f"{m.group(0)!r} is not a before/after pair the code computed")
        for s in _sentences(body):
            nums = {int(x) for x in llm.numbers(s) if "." not in x}
            if nums & file_totals and re.search(rf"\bin {month}\b", s) and not re.search(r"\b(?:files?|lists?|listed)\b", s):
                out.append(f"file total described as {month}'s own: {s[:80]!r}")
            for d in nums & set(diffs):
                if d in plain:      # the same number is also a count: can't tell which one the sentence means
                    continue
                signs = diffs[d]
                up, down = bool(UP.search(s)), bool(DOWN.search(s))
                if (up and not down and signs == {-1}) or (down and not up and signs == {1}):
                    out.append(f"change {d:,} written in the wrong direction: {s[:80]!r}")
            toks = re.findall(r"[A-Za-z][A-Za-z'’.]*", s)
            for i, w in enumerate(toks):
                w2 = re.sub(r"['’]s$", "", w).rstrip(".")
                if not w2 or not w2[0].isupper() or w2 in fwords or w in fwords or w2 in ALLOWED_CAPS:
                    continue
                if i == 0 and w2.lower() in SENTENCE_START_OK | {x.lower() for x in fwords}:
                    continue
                out.append(f"name or word not in the figures: {w2!r}")
        for s in _sentences(body):
            for m in ORG.finditer(s):
                ph = re.sub(r"(?:\s+(?:and|of|the|for))+$", "", m.group(1))
                if llm.norm(ph) not in fnorm:
                    out.append(f"agency name not in the figures: {ph!r}")
        if t is not lead and (k := count_figures(body)) > MAX_NUMBERS:
            out.append(f"bullet has {k} figures; use at most {MAX_NUMBERS}: {t[:50]!r}")
    return sorted(set(out), key=out.index)


def write(f: dict) -> dict:
    """{"status": kept|dropped|error|skipped, "lead", "bullets", "problems", "attempts"}. Never raises."""
    import os
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return {"status": "skipped", "problems": ["ANTHROPIC_API_KEY not set"], "attempts": []}
    ftext = facts_text(model_facts(f))
    attempts = []
    try:
        op = _call(ftext)
        p = problems(op, f)
        attempts.append({"lead": op.lead, "bullets": op.bullets, "problems": p})
        if p:
            op = _call(ftext, redo={"lead": op.lead, "bullets": op.bullets}, why=p)
            p = problems(op, f)
            attempts.append({"lead": op.lead, "bullets": op.bullets, "problems": p})
    except Exception as exc:  # noqa: BLE001 - any failure means the code-written version is used
        return {"status": "error", "problems": [f"{type(exc).__name__}: {exc}"], "attempts": attempts}
    if p:
        return {"status": "dropped", "problems": p, "attempts": attempts}
    return {"status": "kept", "lead": " ".join(op.lead.split()), "bullets": [" ".join(b.split()) for b in op.bullets],
            "problems": [], "attempts": attempts}
