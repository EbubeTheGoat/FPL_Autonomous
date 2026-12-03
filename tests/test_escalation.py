import json

from quality_control.escalation import create_escalation_report, should_escalate
from quality_control.remediation import RemediationController
from quality_control.validation import GateResult


def test_escalation_when_attempts_exhausted():
    controller = RemediationController(max_attempts=3)
    for _ in range(3):
        controller.record_attempt()
    assert should_escalate(controller) is True


def test_no_escalation_when_attempts_remain():
    controller = RemediationController(max_attempts=3)
    controller.record_attempt()
    assert should_escalate(controller) is False


def test_escalation_report_contains_diagnostics_and_diff(tmp_path):
    controller = RemediationController(max_attempts=1)
    controller.record_attempt()
    report_path = tmp_path / "escalation.json"
    failed = GateResult(
        name="pytest",
        passed=False,
        returncode=1,
        stdout="",
        stderr="AssertionError",
    )

    report = create_escalation_report(
        controller,
        [failed],
        report_path,
        git_diff="diff --git a/example.py b/example.py",
        attempt_history=[{"attempt": 1, "summary": "Attempt failed"}],
    )

    stored = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] == "human_intervention_required"
    assert stored["diagnostics"][0]["gate"] == "pytest"
    assert "diff --git" in stored["git_diff"]


def test_escalation_report_redacts_secrets_from_git_diff(tmp_path):
    controller = RemediationController(max_attempts=1)
    controller.record_attempt()
    secret = "ghp_" + ("x" * 32)

    report = create_escalation_report(
        controller,
        [],
        tmp_path / "escalation.json",
        git_diff=f"+TOKEN={secret}",
    )

    assert secret not in report["git_diff"]
    assert "[REDACTED]" in report["git_diff"]
