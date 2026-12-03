from quality_control.remediation import RemediationController


def test_controller_allows_three_repair_attempts():
    controller = RemediationController(max_attempts=3)

    assert controller.can_retry() is True
    controller.record_attempt()
    assert controller.can_retry() is True
    controller.record_attempt()
    assert controller.can_retry() is True
    controller.record_attempt()
    assert controller.can_retry() is False


def test_controller_starts_with_zero_attempts():
    controller = RemediationController(max_attempts=3)

    assert controller.attempts == 0
    assert controller.can_retry() is True
import pytest

from quality_control.remediation import RemediationController


def test_persistent_controller_restores_attempt_count(tmp_path):
    state_path = tmp_path / "external" / "attempts.json"
    first = RemediationController(
        max_attempts=3,
        state_path=state_path,
        signing_key="test-signing-key",
    )
    first.record_attempt()
    first.record_attempt()

    second = RemediationController(
        max_attempts=3,
        state_path=state_path,
        signing_key="test-signing-key",
    )

    assert second.attempts == 2
    assert second.can_retry() is True


def test_persistent_controller_rejects_tampered_state(tmp_path):
    state_path = tmp_path / "attempts.json"
    controller = RemediationController(
        max_attempts=3,
        state_path=state_path,
        signing_key="test-signing-key",
    )
    controller.record_attempt()
    import json

    stored = json.loads(state_path.read_text(encoding="utf-8"))
    stored["attempts"] = 0
    state_path.write_text(json.dumps(stored), encoding="utf-8")

    with pytest.raises(ValueError, match="signature"):
        RemediationController(
            max_attempts=3,
            state_path=state_path,
            signing_key="test-signing-key",
        )


def test_persistent_state_must_be_outside_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    with pytest.raises(ValueError, match="outside"):
        RemediationController(
            max_attempts=3,
            state_path=workspace / "attempts.json",
            signing_key="test-signing-key",
            workspace_root=workspace,
        )
