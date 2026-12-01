"""The OPM file listing: a 200 that isn't a list, or a dataset with no current files, raises instead of reading as
"nothing to update" for that dataset."""
import pytest

from opm_pipeline import api


class R:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


REC = {"filename": "accessions_202609_1", "publishDate": "2026-10-30T16:00:00Z", "version": 1, "current": True,
       "month": "09", "year": "2026"}


def test_error_body_raises(monkeypatch):
    monkeypatch.setattr(api.httpx, "get", lambda *a, **k: R({"message": "service unavailable"}))
    with pytest.raises(ValueError):
        api.list_files("accessions")


def test_one_empty_dataset_raises(monkeypatch):
    monkeypatch.setattr(api.httpx, "get", lambda url, **k: R([] if url.endswith("/separations") else [REC]))
    with pytest.raises(ValueError, match="separations"):
        api.get_site_manifest(["Accessions", "Separations"], "2026-01-01", "2026-12-31")


def test_listing_builds_manifest(monkeypatch):
    monkeypatch.setattr(api.httpx, "get", lambda url, **k: R([REC]))
    m = api.get_site_manifest(["Accessions"], "2026-01-01", "2026-12-31")
    assert list(m) == ["accessions/accessions_202609_v1.parquet"]
