What OPM's new monthly federal workforce files say about hires, departures and headcount, sent when OPM publishes a month; written entirely by code.

- Data: [OPM's EHRI files, copied to Hugging Face by Impact-Map](https://huggingface.co/datasets/impactproject/opm-ehri-data) ([release log](https://github.com/Impact-Map/opm_ehri_data/issues?q=is%3Aissue+%22EHRI+Data+Update%22+in%3Atitle))
- Release check: which month is sent, and when ([run.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/run.py), [data.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/data.py))
- Figures: agency grouping, departure types, tech series and repeated rows ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Comparisons: only with the previous month's first version, since later versions keep adding late-reported actions ([facts.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/facts.py))
- Selection: what the opening and bullets show ([render.py](https://github.com/abigailhaddad/opm_ehri_data-1/blob/main/opm_digest/render.py))
