# EHRI Federal Workforce Data (fork with the EHRI data releases email)

This is a fork of [Impact-Map/opm_ehri_data](https://github.com/Impact-Map/opm_ehri_data), whose pipeline copies OPM's EHRI workforce files (accessions, separations and employment) to Hugging Face. The fork adds the "EHRI data releases" email of the Federal Data Stories newsletter, in [`opm_digest/`](opm_digest/). The data pipeline and dataset are Impact-Map's.

## Links

- Data: [impactproject/opm-ehri-data on Hugging Face](https://huggingface.co/datasets/impactproject/opm-ehri-data), with the [release log](https://github.com/Impact-Map/opm_ehri_data/issues?q=is%3Aissue+%22EHRI+Data+Update%22+in%3Atitle) and a [demo notebook](https://colab.research.google.com/github/Impact-Map/opm_ehri_data/blob/main/demo.ipynb)
- Website, archive and sign-up: [EHRI data releases on Federal Data Stories](https://data-stories.abigailhaddad.com/opm/), with "How this is made" on the same page (written from [`methods/opm.md`](methods/opm.md))
- OPM's own charts: [data.opm.gov](https://data.opm.gov)

## How it works

- [`.github/workflows/daily_check.yml`](.github/workflows/daily_check.yml) runs [`run_daily.py`](run_daily.py) and [`opm_pipeline/`](opm_pipeline/): Impact-Map's pipeline, which finds new OPM files, converts them to parquet and uploads them (see [`HANDOFF.md`](HANDOFF.md))
- [`.github/workflows/opm_digest.yml`](.github/workflows/opm_digest.yml) runs [`opm_digest/`](opm_digest/): the email, written entirely by code, for a newly released month; it says when it saves a draft or sends
- [`facts.py`](opm_digest/facts.py): every number in the email; [`quirks.py`](opm_digest/quirks.py): the checks behind the data quirks section; [`render.py`](opm_digest/render.py): what the email shows; [`config/opm.yaml`](config/opm.yaml): every word of it (topic name, subject, sentences, footer)

## Running locally

```
pip install -r requirements-digest.txt
python -m opm_digest.run --month YYYYMM --mode dry-run --out out
python -m pytest -q tests/test_digest.py
```
