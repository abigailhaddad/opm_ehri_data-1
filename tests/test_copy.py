"""Every word the code writes into the email lives in the text: section of config/opm.yaml: none of it is also typed
into the code, and every key there is used."""
import re
from pathlib import Path

from opm_digest.facts import TEXT

ROOT = Path(__file__).resolve().parents[1]
ALL_CODE = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "opm_digest").rglob("*.py"))
# opening.py holds Claude's prompt and the word lists that check its text: it uses the same words on purpose.
CODE = {p: p.read_text(encoding="utf-8") for p in (ROOT / "opm_digest").rglob("*.py") if p.name != "opening.py"}
MAPS = {"separation_types", "tech_series", "repeat_kinds"}   # looked up by OPM's code or file kind, not by name


def _leaves(d, path=()):
    for k, v in d.items():
        if isinstance(v, dict) and k not in MAPS:
            yield from _leaves(v, path + (k,))
        else:
            yield path + (k,), v


def _strings(v):
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return [str(v)]


def test_no_text_typed_into_code():
    for key, value in _leaves(TEXT):
        for s in _strings(value):
            # a sentence: its first 40 characters anywhere; a short phrase (which prose and prompts can use): as a string literal
            pat = re.escape(s[:40]) if len(s) >= 25 else rf"""(?<!\[)["']{re.escape(s)}["']"""   # not T["key"]
            for p, text in CODE.items():
                assert not re.search(pat, text), f"{p.name} repeats config/opm.yaml text.{'.'.join(key)}: {s!r}"


def test_every_text_key_is_used():
    for key, _ in _leaves(TEXT):
        assert re.search(rf"""\[["']{re.escape(key[-1])}["']\]""", ALL_CODE), key
