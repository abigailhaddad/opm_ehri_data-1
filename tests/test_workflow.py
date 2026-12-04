"""The email workflow uses topic-mail's shared pieces, pinned to one commit: the send-mode action builds the email
step's arguments, and the notify workflow opens an issue when a real run fails or is cancelled (dry-run and example
dispatches are tests and open no issue; topic-mail's own tests cover that rule). And the old unfiltered sender stays
gone."""
import re
from pathlib import Path

import yaml

WF_PATH = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "opm_digest.yml"
WF = yaml.safe_load(WF_PATH.read_text())
NOTIFY = WF["jobs"]["notify"]
PIN = "368f74fb37ae2ca07fbb350b0a20e444f02659fb"


def test_topic_mail_is_pinned_to_one_commit_everywhere():
    text = WF_PATH.read_text() + (WF_PATH.parents[2] / "requirements-digest.txt").read_text()
    refs = re.findall(r"abigailhaddad/topic-mail[^\s@]*@(\S+)", text)
    assert refs and set(refs) == {PIN}, refs


def test_email_step_uses_send_mode_with_the_default_rules():
    step = next(s for s in WF["jobs"]["digest"]["steps"] if s.get("name") == "Build the email")
    assert step["uses"] == f"abigailhaddad/topic-mail/.github/actions/send-mode@{PIN}"
    w = step["with"]
    assert w["run"].startswith("python -m opm_digest.run ") and "${{" not in w["run"]
    assert (w["example"], w["mode"], w["send-enabled"], w["preview-to"]) == (
        "${{ inputs.example }}", "${{ inputs.mode }}", "${{ vars.SEND_ENABLED }}", "${{ secrets.PREVIEW_TO }}")
    assert step["env"]["MONTH"] == "${{ inputs.month }}"
    assert set(w) == {"run", "example", "mode", "send-enabled", "scheduled", "preview-to"}   # every other option at its default


def test_notify_job_calls_topic_mail_after_the_main_job():
    assert NOTIFY["needs"] == "digest" and NOTIFY["if"] == "always()"
    assert NOTIFY["uses"] == f"abigailhaddad/topic-mail/.github/workflows/notify.yml@{PIN}"
    assert NOTIFY["permissions"] == {"issues": "write"}
    assert WF["permissions"]["contents"] == "write"          # the workflow's own permissions are unchanged
    assert NOTIFY["with"] == {"result": "${{ needs.digest.result }}", "title": "EHRI data releases email run failed",
                              "example": "${{ inputs.example == true }}", "mode": "${{ inputs.mode || '' }}",
                              "show_event": True, "scheduled": "${{ inputs.scheduled == true }}"}


def test_a_scheduled_dispatch_acts_as_the_scheduled_run():
    # The newsletter-cron Worker (abigailhaddad/topic-mail cron-trigger/) starts both daily runs with a dispatch,
    # scheduled: true, because GitHub's schedule fired hours late or not at all. send-mode gives it the scheduled
    # run's arguments, notify treats it as a real run, and the repeated-rows alarm opens its issue as on a schedule.
    on = WF[True]
    assert on["workflow_dispatch"]["inputs"]["scheduled"] == {
        "description": "Act as the scheduled run (used by the newsletter-cron Worker)", "type": "boolean", "default": False}
    steps = WF["jobs"]["digest"]["steps"]
    assert next(s for s in steps if s.get("name") == "Build the email")["with"]["scheduled"] == "${{ inputs.scheduled }}"
    alarm = next(s for s in steps if s.get("name", "").startswith("Open an issue if a file repeats"))
    assert alarm["if"] == "github.event_name == 'schedule' || inputs.scheduled"
    assert WF_PATH.read_text().count("event_name") == 1


def test_only_the_worker_starts_the_daily_runs():
    # GitHub's schedule ran hours late and only added a second, late run; the newsletter-cron Worker is the only clock.
    assert set(WF[True]) == {"workflow_dispatch"}


# The old sender: Impact-Map's daily_check.yml step ran send_email.py, which POSTed every new release to Buttondown
# as about_to_send with no tag filter, so it went to every subscriber of every topic. It was removed; a fork sync
# that brings it back fails here, in the test step that runs before opm_digest.yml builds an email.
ROOT = Path(__file__).resolve().parents[1]


def test_the_old_unfiltered_sender_is_gone():
    assert not (ROOT / "send_email.py").exists()
    daily = (ROOT / ".github" / "workflows" / "daily_check.yml").read_text()
    for step in yaml.safe_load(daily)["jobs"]["check-and-update"]["steps"]:
        assert "send_email" not in str(step) and "BUTTONDOWN" not in str(step).upper(), step.get("name")


def test_only_the_newsletter_workflow_reads_the_buttondown_key():
    readers = [p.name for p in (ROOT / ".github" / "workflows").glob("*.y*ml") if "BUTTONDOWN_API_KEY" in p.read_text()]
    assert readers == ["opm_digest.yml"]


def test_no_code_in_the_repo_calls_the_buttondown_api_directly():
    # opm_digest sends through topic-mail (a pinned dependency), which sends to one tag only
    hits = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*.py")
            if ".venv" not in p.parts and p != Path(__file__).resolve()
            and "api.buttondown" in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == []
