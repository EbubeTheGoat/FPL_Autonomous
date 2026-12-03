from quality_control.diagnostics import redact_secrets
from quality_control.remediation import RemediationController


def test_redactor_hides_bearer_credentials():
    value = "Authorization: Bearer " + "a" * 40
    redacted = redact_secrets(value)
    assert "a" * 40 not in redacted
    assert "[REDACTED]" in redacted


def test_persistent_attempt_state_requires_a_signing_key(tmp_path):
    try:
        RemediationController(
            state_path=tmp_path / "attempts.json",
            signing_key=None,
        )
    except ValueError as exc:
        assert "signing_key" in str(exc)
    else:
        raise AssertionError("Persistent state must require a signing key")


def test_attempt_limit_cannot_be_exceeded():
    controller = RemediationController(max_attempts=1)
    controller.record_attempt()
    try:
        controller.record_attempt()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Attempt limit was exceeded")
