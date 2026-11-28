"""How the OPM email is made. Shown on data-stories.abigailhaddad.com/opm/#how (from methods/opm.md,
which `python -m opm_digest.methods` writes); each email ends with one line linking there. tests/test_digest.py
checks the committed file matches this module and states nothing that lives in code.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "opm"

REPO = "https://github.com/abigailhaddad/opm_ehri_data-1"
CODE = REPO + "/blob/main/opm_digest/"

# One sentence, then one bullet per step linking to the file that holds its rules. No cutoffs, series codes,
# counts or model ids here: they live in the linked files, so this page can't drift from them.
METHOD = f"""\
What OPM's new monthly federal workforce files say about hires, departures and headcount, sent when OPM publishes \
a month; written entirely by code.

- Data: [OPM's EHRI files, copied to Hugging Face by Impact-Map](https://huggingface.co/datasets/impactproject/opm-ehri-data) \
([release log](https://github.com/Impact-Map/opm_ehri_data/issues?q=is%3Aissue+%22EHRI+Data+Update%22+in%3Atitle))
- Release check: which month is sent, and when ([run.py]({CODE}run.py), [data.py]({CODE}data.py))
- Figures: agency grouping, departure types and tech series ([facts.py]({CODE}facts.py))
- Versions: figures come from the earliest version of the month's files on the mirror; the email says when that \
is a re-issue ([run.py]({CODE}run.py), [data.py]({CODE}data.py))
- Late reporting: each month's file also carries actions that took effect in earlier months, so a month's count \
keeps growing in later files ([facts.py]({CODE}facts.py))
- Comparisons: only with the previous month's first version, which is at the same stage ([facts.py]({CODE}facts.py))
- Hires and departures: actions that took effect in the month itself; other counts are every action in the month's \
file ([facts.py]({CODE}facts.py))
- Selection: what the opening and bullets show ([render.py]({CODE}render.py))
- Caveat: some rows repeat across monthly files, and every row is counted; the email flags repeats only when the \
share is unusually large ([facts.py]({CODE}facts.py), [config/opm.yaml]({REPO}/blob/main/config/opm.yaml))
"""


def footer() -> str:
    """The email's last line (render.body adds TEXT["written_with_claude"] only for the opt-in Claude opening)."""
    from .facts import TEXT
    return TEXT["footer"].format(site=SITE, slug=SLUG, repo=REPO)


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
