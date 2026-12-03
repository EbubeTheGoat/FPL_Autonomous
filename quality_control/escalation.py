from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from quality_control.diagnostics import create_diagnostics, redact_secrets
from quality_control.remediation import RemediationController
from quality_control.validation import GateResult


def should_escalate(controller: RemediationController) -> bool:
    return not controller.can_retry()


def create_escalation_report(
    controller: RemediationController,
    results: Iterable[GateResult],
    output_path: str | Path,
    *,
    git_diff: str = "",
    attempt_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write a redacted, machine-readable handoff for human intervention."""
    if not should_escalate(controller):
        raise ValueError(
            "Human escalation is only available after repair attempts are exhausted"
        )

    result_list = list(results)
    diagnostics = create_diagnostics(result_list)

    def redact_value(value: Any) -> Any:
        if isinstance(value, str):
            return redact_secrets(value)
        if isinstance(value, list):
            return [redact_value(item) for item in value]
        if isinstance(value, dict):
            return {key: redact_value(item) for key, item in value.items()}
        return value

    report = {
        "status": "human_intervention_required",
        "created_at": datetime.now(UTC).isoformat(),
        "attempts_used": controller.attempts,
        "maximum_attempts": controller.max_attempts,
        "diagnostics": [item.to_dict() for item in diagnostics],
        "attempt_history": redact_value(attempt_history or []),
        "git_diff": redact_secrets(git_diff),
        "instruction": (
            "Stop autonomous changes. Human authorization is required before resuming."
        ),
    }
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
