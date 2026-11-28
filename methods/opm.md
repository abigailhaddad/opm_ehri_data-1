What OPM's new monthly federal workforce files say about hires, departures and headcount, sent when OPM publishes a month; written entirely by code.

- Data: [OPM's EHRI files, copied to Hugging Face by Impact-Map](https://huggingface.co/datasets/impactproject/opm-ehri-data) ([release log](https://github.com/Impact-Map/opm_ehri_data/issues?q=is%3Aissue+%22EHRI+Data+Update%22+in%3Atitle))
- Release check: which month is sent, and when ([run.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/run.py), [data.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/data.py))
- Figures: agency grouping, departure types, tech series and repeated rows ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Versions: figures come from the earliest version of the month's files on the mirror; the email says when that is a re-issue ([run.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/run.py), [data.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/data.py))
- Late reporting: each month's file also carries actions that took effect in earlier months, so a month's count keeps growing in later files ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Comparisons: only with the previous month's first version, which is at the same stage ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Hires and departures: actions that took effect in the month itself; other counts are every action in the month's file, apart from repeated rows ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Repeated rows: a row identical to one in the previous month's file is left out of every count and comparison except file totals and headcount, on both sides of each comparison ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Selection: what the opening and bullets show ([render.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/render.py))
- Caveat: the files have no person identifier, so a repeated row can also be two real actions that look alike, and leaving it out can undercount.
- Caveat: OPM's public files have no separate departure category for removals.
