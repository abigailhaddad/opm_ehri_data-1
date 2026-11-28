"""Which files are on the Hugging Face mirror, which month is the newest release, and the release's GitHub issue.

Files are named <kind>/<kind>_<YYYYMM>_v<N>.parquet. OPM re-issues earlier months as new versions (v2, v3...), and a
re-issue is usually smaller than the first version. So:

* "the release" is the newest month that has both an accessions and a separations file;
* a month's "first report" is its lowest version on the mirror (v1 for every month since the mirror started tracking
  versions; older months may only have later versions, and then no first-report comparison is made);
* history (for "first hire in this series in N months") uses each month's highest version.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import requests

HF_REPO = "impactproject/opm-ehri-data"
HF_URL = f"https://huggingface.co/datasets/{HF_REPO}"
ISSUE_REPO = "Impact-Map/opm_ehri_data"
ISSUE_LIST_URL = (f"https://github.com/{ISSUE_REPO}/issues?q=is%3Aissue+%22EHRI+Data+Update%22+in%3Atitle")
FILE_RE = re.compile(r"^(accessions|separations|employment)/\1_(\d{6})_v(\d+)\.parquet$")
KINDS = ("accessions", "separations", "employment")


def parse_files(paths) -> dict[tuple[str, str], list[int]]:
    """{(kind, 'YYYYMM'): sorted versions} from repo paths; anything else is ignored."""
    out: dict[tuple[str, str], list[int]] = {}
    for p in paths:
        m = FILE_RE.match(p)
        if m:
            out.setdefault((m.group(1), m.group(2)), []).append(int(m.group(3)))
    return {k: sorted(v) for k, v in out.items()}


def list_files() -> dict[tuple[str, str], list[int]]:
    from huggingface_hub import HfApi
    return parse_files(HfApi().list_repo_files(HF_REPO, repo_type="dataset"))


def path(kind: str, yyyymm: str, version: int) -> str:
    return f"{kind}/{kind}_{yyyymm}_v{version}.parquet"


def file_url(p: str) -> str:
    return f"{HF_URL}/blob/main/{p}"


def newest_release(files: dict) -> str | None:
    """The newest month with both an accessions and a separations file."""
    acc = {m for k, m in files if k == "accessions"}
    sep = {m for k, m in files if k == "separations"}
    both = sorted(acc & sep)
    return both[-1] if both else None


def first(files: dict, kind: str, yyyymm: str) -> str | None:
    v = files.get((kind, yyyymm))
    return path(kind, yyyymm, v[0]) if v else None


def latest(files: dict, kind: str, yyyymm: str) -> str | None:
    v = files.get((kind, yyyymm))
    return path(kind, yyyymm, v[-1]) if v else None


def first_report(files: dict, kind: str, yyyymm: str) -> str | None:
    """The month's v1 file, or None if the mirror doesn't have v1 (then a first-report comparison isn't fair)."""
    v = files.get((kind, yyyymm))
    return path(kind, yyyymm, 1) if v and v[0] == 1 else None


def prev_month(yyyymm: str, n: int = 1) -> str:
    y, m = int(yyyymm[:4]), int(yyyymm[4:])
    k = y * 12 + (m - 1) - n
    return f"{k // 12}{k % 12 + 1:02d}"


def month_label(yyyymm: str) -> str:
    return dt.date(int(yyyymm[:4]), int(yyyymm[4:]), 1).strftime("%B %Y")


def month_name(yyyymm: str) -> str:
    return dt.date(int(yyyymm[:4]), int(yyyymm[4:]), 1).strftime("%B")


def edition(yyyymm: str) -> str:
    """The post's week date: the first of the release month."""
    return f"{yyyymm[:4]}-{yyyymm[4:]}-01"


def uploaded_at(paths: list[str]) -> dt.datetime | None:
    """When the newest of these files was last committed to the mirror (for a first version, its upload)."""
    from huggingface_hub import HfApi
    info = HfApi().get_paths_info(HF_REPO, paths, repo_type="dataset", expand=True)
    dates = [i.last_commit.date for i in info if getattr(i, "last_commit", None)]
    return max(dates) if dates else None


def download(p: str, cache: Path) -> Path:
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(HF_REPO, p, repo_type="dataset", local_dir=str(cache)))


def release_issue(yyyymm: str, token: str | None = None) -> dict | None:
    """Impact-Map's "EHRI Data Update" issue that lists this month's accessions v1 file under **New months**
    (the earliest, if several). None if there isn't one yet or GitHub can't be reached."""
    want = f"accessions/accessions_{yyyymm}_v1.parquet"
    h = {"Accept": "application/vnd.github+json", "User-Agent": "opm-digest"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    found = []
    url = f"https://api.github.com/repos/{ISSUE_REPO}/issues"
    params = {"state": "all", "per_page": 100}
    try:
        for _ in range(10):
            r = requests.get(url, headers=h, params=params, timeout=30)
            if r.status_code != 200:
                return None
            for i in r.json():
                if "pull_request" in i or not str(i.get("title", "")).startswith("EHRI Data Update"):
                    continue
                for line in str(i.get("body") or "").splitlines():
                    if line.startswith("**New months:**") and f"`{want}`" in line:
                        found.append({"number": i["number"], "url": i["html_url"], "title": i["title"],
                                      "created_at": i["created_at"]})
            nxt = r.links.get("next", {}).get("url")
            if not nxt:
                break
            url, params = nxt, None
    except requests.RequestException:
        return None
    return min(found, key=lambda x: x["created_at"]) if found else None
