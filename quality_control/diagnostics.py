from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from quality_control.validation import GateResult


_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(
        r"(?i)(\b(?:api[_-]?key|client[_-]?secret|password|passwd|token|secret)"
        r"\b\s*[:=]\s*['\"]?)[A-Za-z0-9._~+/=-]{8,}"
    ),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r'(?i)("(?:secret|match)"\s*:\s*")[^"]*(")'),
]


def redact_secrets(value: str) -> str:
    """Redact common credential formats before storing or displaying output."""
    redacted = value
    for pattern in _SECRET_PATTERNS:
        if pattern.groups:
            redacted = pattern.sub(
                lambda match: (
                    f"{match.group(1)}[REDACTED]{match.group(2)}"
                    if pattern.groups > 1
                    else f"{match.group(1)}[REDACTED]"
                ),
                redacted,
            )
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


@dataclass(frozen=True)
class Diagnostic:
    gate: str
    passed: bool
    returncode: int | None
    description: str
    tool: str = "unavailable"
    tool_version: str = "unavailable"
    rule_id: str = "unavailable"
    severity: str = "unavailable"
    file_path: str = "unavailable"
    line: int | str = "unavailable"
    column: int | str = "unavailable"
    assertion: str = "unavailable"
    raw_output: str = ""
    timestamp: str = "unavailable"
    run_id: str = "unavailable"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key, value in tuple(data.items()):
            if value is None or value == "":
                data[key] = "unavailable"
        return data


def _structured_findings(raw: str) -> list[dict[str, Any]]:
    """Extract findings from Semgrep, Bandit, Gitleaks, Pyright, Ruff or pip-audit."""
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []

    if isinstance(payload, dict):
        diagnostics = payload.get("generalDiagnostics")
        if isinstance(diagnostics, list):
            findings = []
            for item in diagnostics:
                location = item.get("range", {}).get("start", {})
                findings.append(
                    {
                        "rule_id": item.get("rule", "unavailable"),
                        "severity": item.get("severity", "unavailable"),
                        "file_path": item.get("file", "unavailable"),
                        "line": (
                            int(location["line"]) + 1
                            if "line" in location
                            else "unavailable"
                        ),
                        "column": (
                            int(location["character"]) + 1
                            if "character" in location
                            else "unavailable"
                        ),
                        "description": item.get("message", "Type-checking finding"),
                    }
                )
            return findings

        dependencies = payload.get("dependencies")
        if isinstance(dependencies, list):
            findings = []
            for dependency in dependencies:
                for vulnerability in dependency.get("vulns", []):
                    description = (
                        f"{dependency.get('name', 'Dependency')} "
                        f"{dependency.get('version', '')}: "
                        f"{vulnerability.get('description', 'Vulnerable dependency')}"
                    )
                    findings.append(
                        {
                            "rule_id": vulnerability.get("id", "unavailable"),
                            "severity": "high",
                            "description": description,
                        }
                    )
            return findings

        results = payload.get("results")
        if isinstance(results, list):
            payload = results
        else:
            return []

    if not isinstance(payload, list):
        return []

    findings = []
    for finding in payload:
        if not isinstance(finding, dict):
            continue

        extra = finding.get("extra")
        if isinstance(extra, dict):
            start = finding.get("start", {})
            findings.append(
                {
                    "rule_id": finding.get("check_id", "unavailable"),
                    "severity": extra.get("severity", "unavailable"),
                    "file_path": finding.get("path", "unavailable"),
                    "line": (
                        start.get("line", "unavailable")
                        if isinstance(start, dict)
                        else "unavailable"
                    ),
                    "column": (
                        start.get("col", "unavailable")
                        if isinstance(start, dict)
                        else "unavailable"
                    ),
                    "description": extra.get("message", "Static-analysis finding"),
                }
            )
            continue

        if "test_id" in finding:
            findings.append(
                {
                    "rule_id": finding.get("test_id", "unavailable"),
                    "severity": finding.get("issue_severity", "unavailable"),
                    "file_path": finding.get("filename", "unavailable"),
                    "line": finding.get("line_number", "unavailable"),
                    "description": finding.get("issue_text", "Security finding"),
                }
            )
            continue

        if "RuleID" in finding:
            findings.append(
                {
                    "rule_id": finding.get("RuleID", "unavailable"),
                    "severity": "high",
                    "file_path": finding.get("File", "unavailable"),
                    "line": finding.get("StartLine", "unavailable"),
                    "column": finding.get("StartColumn", "unavailable"),
                    "description": finding.get("Description", "Secret detected"),
                }
            )
            continue

        if "code" in finding and "message" in finding:
            location = finding.get("location", {})
            findings.append(
                {
                    "rule_id": finding.get("code", "unavailable"),
                    "severity": "error",
                    "file_path": finding.get("filename", "unavailable"),
                    "line": location.get("row", "unavailable"),
                    "column": location.get("column", "unavailable"),
                    "description": finding.get("message", "Lint finding"),
                }
            )

    return findings


def create_diagnostic(
    result: GateResult,
    run_id: str | None = None,
    finding: dict[str, Any] | None = None,
) -> Diagnostic:
    raw_output = result.output
    safe_output = redact_secrets(raw_output)
    fields = finding or {}

    if result.error:
        description = result.error
    elif fields.get("description"):
        description = str(fields["description"])
    elif result.stderr:
        description = result.stderr
    elif result.stdout:
        description = result.stdout
    else:
        description = (
            "Gate passed"
            if result.passed
            else "Gate failed without additional output"
        )

    assertion_match = re.search(
        r"(?:AssertionError|E\s+assert[^\r\n]*|assertion failed[^\r\n]*)",
        safe_output,
        flags=re.IGNORECASE,
    )
    tool = {
        "compileall": "python",
        "security-tests": "pytest",
        "ruff-format": "ruff",
        "uv-lock-check": "uv",
        "protected-files": "protected-file-policy",
    }.get(result.name, result.name)

    return Diagnostic(
        gate=result.name,
        passed=result.passed,
        returncode=result.returncode,
        description=redact_secrets(description).strip(),
        tool=tool,
        tool_version=result.tool_version,
        rule_id=str(fields.get("rule_id", "unavailable")),
        severity=str(fields.get("severity", "unavailable")),
        file_path=str(fields.get("file_path", "unavailable")),
        line=fields.get("line", "unavailable"),
        column=fields.get("column", "unavailable"),
        assertion=(
            assertion_match.group(0) if assertion_match else "unavailable"
        ),
        raw_output=safe_output,
        timestamp=datetime.now(UTC).isoformat(),
        run_id=run_id or result.run_id or str(uuid.uuid4()),
    )


def create_diagnostics(
    results: list[GateResult],
    run_id: str | None = None,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    for result in results:
        findings = _structured_findings(result.output)
        if findings:
            diagnostics.extend(
                create_diagnostic(result, run_id=run_id, finding=item)
                for item in findings
            )
        else:
            diagnostics.append(create_diagnostic(result, run_id=run_id))
    return diagnostics
