"""Every word the code writes into the email lives in the text: section of config/opm.yaml: none of it is also typed
into the code, and every key there is used."""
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
