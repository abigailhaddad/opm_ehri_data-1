"""The OPM topic of the Federal Data Stories newsletter (its name and every word of the email: config/opm.yaml text:).

When OPM publishes a new month of EHRI accessions and separations files (mirrored by Impact-Map's daily_check to
huggingface.co/datasets/impactproject/opm-ehri-data), build a short email from those files, every number computed
here with pandas, and send it to the topic's Buttondown subscribers through topic-mail. See run.py.
"""
