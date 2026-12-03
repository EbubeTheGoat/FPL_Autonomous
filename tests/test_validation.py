
import subprocess

from quality_control.validation import GateResult, run_gate


def test_run_gate_passes_when_command_succeeds(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout="All checks passed",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate("pytest", ["python", "-m", "pytest"])

    assert isinstance(result, GateResult)
    assert result.name == "pytest"
    assert result.passed is True
    assert result.returncode == 0


def test_run_gate_fails_when_command_returns_nonzero(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args,
            returncode=1,
            stdout="",
            stderr="Test failure",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate("pytest", ["python", "-m", "pytest"])

    assert result.passed is False
    assert result.returncode == 1
    assert "Test failure" in result.stderr


def test_run_gate_fails_when_command_is_missing(monkeypatch):
    def fake_run(*args, **kwargs):
        raise FileNotFoundError("Command not found")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate("ruff", ["ruff", "check", "."])

    assert result.passed is False
    assert result.returncode is None
    assert result.error is not None


def test_run_gate_fails_when_command_times_out(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=args[0],
            timeout=1,
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate(
        "pytest",
        ["python", "-m", "pytest"],
        timeout_seconds=1,
    )

    assert result.passed is False
    assert result.error is not None


def test_failed_command_preserves_stdout(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args,
            returncode=1,
            stdout="3 tests passed",
            stderr="1 test failed",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate("pytest", ["python", "-m", "pytest"])

    assert result.passed is False
    assert result.stdout == "3 tests passed"
    assert result.stderr == "1 test failed"


def test_successful_command_can_have_stderr(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout="All checks passed",
            stderr="Warning: deprecated API",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate("ruff", ["ruff", "check", "."])

    assert result.passed is True
    assert "deprecated API" in result.stderr


def test_timeout_preserves_partial_output(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=args[0],
            timeout=1,
            output="Partial output",
            stderr="Still running",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_gate(
        "pytest",
        ["python", "-m", "pytest"],
        timeout_seconds=1,
    )

    assert result.passed is False
    assert result.stdout == "Partial output"
    assert result.stderr == "Still running"
