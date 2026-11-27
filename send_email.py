"""Email new OPM data to the "OPM data releases" topic of the Federal Data Stories newsletter.

The list is shared with other topics (J&A digest, RFP Watch, ...), so this goes through topic-mail,
which sends only to subscribers tagged with the topic and refuses if the tag is missing. It never
posts to the whole list.

Saves a checked draft by default. Repository variable OPM_EMAIL_SEND=true makes it send.
One email per day at most: the edition is the run's UTC date, and topic-mail never sends an edition twice.
"""
import datetime as dt
import json
import os
import sys

TOPIC = "OPM data releases"

api_key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
subject = os.environ.get("EMAIL_SUBJECT", "").strip()
if os.path.exists("email_body.txt"):
    with open("email_body.txt") as f:
        body = f.read()
else:
    body = os.environ.get("EMAIL_BODY", "")

if not api_key:
    # Email is optional (see HANDOFF.md): the GitHub Issue each run opens is the
    # notification. With no BUTTONDOWN_API_KEY secret, skip without failing the run.
    print("BUTTONDOWN_API_KEY not set; skipping the email (the GitHub Issue is the notification)")
    sys.exit(0)
if not subject or not body.strip():
    print("ERROR: empty subject or body; not emailing")
    sys.exit(1)

from topic_mail import send  # noqa: E402  (only needed once there is a key)

mode = "send" if os.environ.get("OPM_EMAIL_SEND", "").strip().lower() == "true" else "draft"
edition = dt.datetime.now(dt.timezone.utc).date().isoformat()
r = send(TOPIC, subject[:250], body, edition=edition, mode=mode)
print(json.dumps({"topic": TOPIC, "edition": edition, "mode": mode,
                  **{k: r.get(k) for k in ("action", "id", "status", "url")}}))
