
from quality_control.validation import run_validation


def test_run_validation_executes_all_gates(monkeypatch):
    executed = []

    def fake_run_gate(name, command, timeout_seconds=300):
        executed.append(name)

        from quality_control.validation import GateResult

        return GateResult(
            name=name,
            passed=True,
            returncode=0,
            stdout="Passed",
            stderr="",
        )

    monkeypatch.setattr(
        "quality_control.validation.run_gate",
        fake_run_gate,
    )

    results = run_validation()

    assert len(results) > 0
    assert len(executed) == len(results)
    assert all(result.passed for result in results)


def test_run_validation_reports_failed_gate(monkeypatch):
    from quality_control.validation import GateResult

    def fake_run_gate(name, command, timeout_seconds=300):
        return GateResult(
            name=name,
            passed=name != "pytest",
            returncode=0 if name != "pytest" else 1,
            stdout="",
            stderr="Test failure" if name == "pytest" else "",
        )

    monkeypatch.setattr(
        "quality_control.validation.run_gate",
        fake_run_gate,
    )

    results = run_validation()

    assert any(not result.passed for result in results)


def test_gate_policy_contains_all_required_scanners():
    from quality_control.validation import load_gate_policy

    policy = load_gate_policy()
    names = {gate["name"] for gate in policy["gates"]}

    assert {
        "compileall",
        "pyright",
        "pytest",
        "ruff",
        "ruff-format",
        "bandit",
        "semgrep",
        "gitleaks",
        "pip-audit",
        "uv-lock-check",
        "protected-files",
        "security-tests",
    } <= names


def test_missing_gate_policy_fails_closed(tmp_path):
    results = run_validation(policy_path=tmp_path / "missing-policy.yaml")

    assert len(results) == 1
    assert results[0].name == "policy-load"
    assert results[0].passed is False
    assert results[0].error is not None
