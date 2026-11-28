"""How the OPM data releases email is made. Shown on data-stories.abigailhaddad.com/opm/#how (from methods/opm.md,
which `python -m opm_digest.methods` writes); each email ends with one line linking there. Keep this in step with
facts.py, render.py, opening.py and run.py; tests/test_digest.py checks the committed file matches this module.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE = "https://data-stories.abigailhaddad.com"
SLUG = "opm"

METHOD = """\
When OPM publishes a new month of its EHRI workforce files, this email reports what the new accessions (people \
joining an agency: new hires and transfers in) and separations (people leaving) files say. Impact-Map's pipeline \
(github.com/Impact-Map/opm_ehri_data) copies OPM's files to huggingface.co/datasets/impactproject/opm-ehri-data and \
opens a GitHub issue for each release. A job on github.com/abigailhaddad/opm_ehri_data-1 checks that copy daily and \
builds the email when a month appears that has both files and hasn't been sent; it sends only for a release that \
reached the copy in the past 10 days, so old months are never sent late.

Every number is computed with pandas from OPM's files. One row is one personnel action. Agencies are grouped by \
OPM's agency code (so the Army, Navy and Air Force are separate from the rest of Defense) and named as OPM names \
them, with abbreviations such as "Nat" written out. Departure types are OPM's separation categories in plain words; \
OPM's public files have no separate category for removals. "Deferred resignations" counts departures with OPM's \
DRP indicator set to Y. Tech jobs are occupational series 2210 (IT management), 1550 (computer science) and 1560 \
(data science). "First hire in at least N months' files" means no accession in that series appears in any of the \
previous N monthly files (each month's newest version), N up to 24. Headcount is the row count of the month's \
employment file.

Late reporting: a month's file includes actions that took effect in earlier months, sometimes years earlier, and \
later files keep adding actions for a month after its own file is out. So a month's first file undercounts that \
month, and the newest months most. The email gives both the file \
total and how many actions took effect in the month itself, and compares only with the previous month's first \
file (v1), which is at the same stage. It never compares with a year earlier, whose count has had a year to grow. \
OPM also re-issues earlier months as new versions, which are usually a little smaller than the first.

Repeated rows: the files have no person identifier. When an unusual share (2% or more) of a file's rows are \
identical in every column to rows in the previous month's file, the email says so, since some may be one action \
listed twice; in most months fewer than 0.5% are.

Under the opening, a "Since <previous month>" list is written entirely by code: hires and departures that took \
effect in each month, the agencies whose file counts rose most, deferred resignations, reductions in force and \
headcount, each with its change from the previous month's first file.

The opening and bullets are written by Claude, an AI model, from the figures above, and checked in code before \
use: every number must be one the code computed, every capitalized name must appear in the figures, there can be \
no comparison with earlier years and no claim that a count is complete or final. If the text fails the checks \
twice, the email goes out with the code-written version instead. Code: github.com/abigailhaddad/opm_ehri_data-1 \
(opm_digest/).
"""


def footer() -> str:
    return f"How this is made, and past editions: {SITE}/{SLUG}/#how"


def text() -> str:
    return METHOD


def write(root: Path) -> Path:
    p = root / "methods" / f"{SLUG}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text(), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(write(Path(sys.argv[1] if len(sys.argv) > 1 else ".")))
