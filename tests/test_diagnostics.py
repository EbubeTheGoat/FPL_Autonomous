import json

from quality_control.diagnostics import create_diagnostic, create_diagnostics
from quality_control.validation import GateResult


def test_diagnostic_captures_gate_failure():
    result = GateResult(
        name="pytest",
        passed=False,
        returncode=1,
        stdout="",
        stderr="AssertionError: expected 10, got 5",
    )

    diagnostic = create_diagnostic(result)

    assert diagnostic.gate == "pytest"
    assert diagnostic.passed is False
    assert diagnostic.returncode == 1
    assert "AssertionError" in diagnostic.description


def test_diagnostic_marks_missing_command():
    result = GateResult(
        name="ruff",
        passed=False,
        returncode=None,
        stdout="",
        stderr="",
        error="Command not found",
    )

    diagnostic = create_diagnostic(result)

    assert diagnostic.passed is False
    assert diagnostic.returncode is None
    assert diagnostic.description == "Command not found"


def test_diagnostic_redacts_secret_values():
    secret = "sk-" + "proj-" + ("a" * 36)
    result = GateResult(
        name="semgrep",
        passed=False,
        returncode=1,
        stdout=json.dumps({"results": []}),
        stderr=f"Found token: {secret}",
    )

    diagnostic = create_diagnostic(result)

    assert secret not in diagnostic.description
    assert "[REDACTED]" in diagnostic.description
    assert diagnostic.run_id
    assert diagnostic.timestamp


def test_gitleaks_secret_fields_are_redacted():
    result = GateResult(
        name="gitleaks",
        passed=False,
        returncode=1,
        stdout=json.dumps(
            [
                {
                    "RuleID": "generic",
                    "Secret": "hiddencredential123",
                    "Match": "hiddencredential123",
                }
            ]
        ),
        stderr="",
    )

    diagnostic = create_diagnostic(result)

    assert "hiddencredential123" not in diagnostic.raw_output
    assert "[REDACTED]" in diagnostic.raw_output


def test_semgrep_json_populates_rule_and_source_location():
    result = GateResult(
        name="semgrep",
        passed=False,
        returncode=1,
        stdout=json.dumps(
            {
                "results": [
                    {
                        "check_id": "python.test-rule",
                        "path": "src/example.py",
                        "start": {"line": 7, "col": 3},
                        "extra": {
                            "severity": "ERROR",
                            "message": "Unsafe call",
                        },
                    }
                ]
            }
        ),
        stderr="",
    )

    diagnostic = create_diagnostics([result])[0]

    assert diagnostic.rule_id == "python.test-rule"
    assert diagnostic.severity == "ERROR"
    assert diagnostic.file_path == "src/example.py"
    assert diagnostic.line == 7
    assert diagnostic.column == 3
