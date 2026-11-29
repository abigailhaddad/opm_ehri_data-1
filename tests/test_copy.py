"""Every word the code writes into the email lives in the text: section of config/opm.yaml: none of it is also typed
into the code, and every key there is used."""
import re
from pathlib import Path

from topic_mail import checks

from opm_digest.facts import TEXT

ROOT = Path(__file__).resolve().parents[1]
ALL_CODE = sorted((ROOT / "opm_digest").rglob("*.py"))
# opening.py holds Claude's prompt and the word lists that check its text: it uses the same words on purpose.
CODE = [p for p in ALL_CODE if p.name != "opening.py"]
MAPS = {"separation_types", "tech_series", "repeat_kinds"}   # looked up by OPM's code or file kind, not by name


def test_no_text_typed_into_code():
    assert not checks.text_in_code_problems(TEXT, CODE)


def test_every_text_key_is_used():
    assert not checks.unused_text_keys(TEXT, ALL_CODE, skip=MAPS)


def test_no_single_word_text_typed_into_code():
    # The shared check skips one-word values (they are also identifiers). This repo's old test caught them as whole
    # string literals, so keep that: a one-word value in the yaml must not also be a quoted string in the code,
    # other than as a lookup key (T["up"]).
    bad = [f"{p.name} repeats text {'.'.join(map(str, k))}: {v!r}"
           for k, v in checks.text_leaves(TEXT) if isinstance(v, str) and v.strip() and " " not in v.strip()
           for p in CODE if re.search(rf"""(?<!\[)["']{re.escape(v)}["']""", p.read_text(encoding="utf-8"))]
    assert not bad, bad
