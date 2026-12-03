
from quality_control.validation import GateResult
from scripts.validate import main


def test_cli_returns_nonzero_when_a_required_gate_fails(monkeypatch):
    monkeypatch.setattr(
        "scripts.validate.run_validation",
        lambda **kwargs: [
            GateResult(
                name="pytest",
                passed=False,
                returncode=1,
                stdout="",
                stderr="failed",
            )
        ],
    )

    assert main(["--json"]) == 1


def test_cli_escalates_after_three_external_repair_attempts(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "scripts.validate.run_validation",
        lambda **kwargs: [
            GateResult(
                name="pytest",
                passed=False,
                returncode=1,
                stdout="",
                stderr="test failed",
            )
        ],
    )
    monkeypatch.setenv("QC_STATE_DIR", str(tmp_path / "external-state"))
    monkeypatch.setenv("QC_STATE_HMAC_KEY", "test-external-signing-key")
    monkeypatch.setenv("QC_TASK_ID", "task-123")

    args = ["--record-repair-attempt", "--report-dir", str(tmp_path / "reports")]
    assert main(args) == 1
    assert main(args) == 1
    assert main(args) == 2
