from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import gettempdir

from quality_control.diagnostics import create_diagnostics, redact_secrets
from quality_control.escalation import create_escalation_report, should_escalate
from quality_control.remediation import RemediationController
from quality_control.validation import run_validation


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _git_diff(base_ref: str | None, head_ref: str | None) -> str:
    import subprocess

    if not (base_ref and head_ref):
        return ""
    completed = subprocess.run(
        ["git", "diff", "--no-ext-diff", f"{base_ref}...{head_ref}"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout if completed.returncode == 0 else completed.stderr


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the FPL project quality-control gates."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON.",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=Path(gettempdir()) / "fpl-quality-control-reports",
        help="Directory for redacted validation reports.",
    )
    parser.add_argument(
        "--base-ref",
        help="Git base ref for protected-file comparison.",
    )
    parser.add_argument(
        "--head-ref",
        help="Git head ref for protected-file comparison.",
    )
    parser.add_argument(
        "--record-repair-attempt",
        action="store_true",
        help="Record one failed repair attempt in externally signed state.",
    )
    parser.add_argument(
        "--attempt-history",
        type=Path,
        help="Optional JSON file containing the external controller's repair history.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.base_ref:
        os.environ["QC_BASE_REF"] = args.base_ref
    if args.head_ref:
        os.environ["QC_HEAD_REF"] = args.head_ref

    original_cwd = Path.cwd()
    try:
        os.chdir(PROJECT_ROOT)
        results = run_validation()
    finally:
        os.chdir(original_cwd)

    run_id = next(
        (item.run_id for item in results if item.run_id != "unavailable"),
        "unavailable",
    )
    failed = [item for item in results if item.required and not item.passed]
    diagnostics = create_diagnostics(failed, run_id=run_id)
    report = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "passed": not failed,
        "summary": {
            "total": len(results),
            "passed": sum(item.passed for item in results),
            "failed": len(failed),
            "required_failed": len(failed),
        },
        "gates": [
            {
                **item.to_dict(),
                "stdout": redact_secrets(item.stdout),
                "stderr": redact_secrets(item.stderr),
                "error": redact_secrets(item.error) if item.error else None,
            }
            for item in results
        ],
        "diagnostics": [item.to_dict() for item in diagnostics],
    }

    report_dir = args.report_dir
    if not report_dir.is_absolute():
        report_dir = PROJECT_ROOT / report_dir
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"validation-{run_id}.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Quality validation: {'PASSED' if not failed else 'FAILED'}")
        for result in results:
            status = "PASS" if result.passed else "FAIL"
            print(f"[{status}] {result.name}")
            if not result.passed:
                detail = result.error or result.stderr or result.stdout
                if detail:
                    print(f"       {redact_secrets(detail).strip()}")
        print(f"\nReport: {report_path}")

    if failed and args.record_repair_attempt:
        state_dir = os.environ.get("QC_STATE_DIR")
        signing_key = os.environ.get("QC_STATE_HMAC_KEY")
        task_id = os.environ.get("QC_TASK_ID")
        if not (state_dir and signing_key and task_id):
            print(
                "Cannot record a repair attempt: QC_STATE_DIR, QC_STATE_HMAC_KEY "
                "and QC_TASK_ID must be supplied by the external controller.",
                file=sys.stderr,
            )
            return 1
        if not all(character.isalnum() or character in "._-" for character in task_id):
            print("QC_TASK_ID contains unsupported characters.", file=sys.stderr)
            return 1

        try:
            controller = RemediationController(
                max_attempts=3,
                state_path=Path(state_dir) / f"{task_id}.json",
                signing_key=signing_key,
                workspace_root=PROJECT_ROOT,
            )
            if controller.can_retry():
                controller.record_attempt()
            if should_escalate(controller):
                history = []
                if args.attempt_history:
                    history = json.loads(
                        args.attempt_history.read_text(encoding="utf-8")
                    )
                escalation_path = report_dir / f"escalation-{run_id}.json"
                create_escalation_report(
                    controller,
                    failed,
                    escalation_path,
                    git_diff=_git_diff(args.base_ref, args.head_ref),
                    attempt_history=history,
                )
                print(f"Human escalation required. Report: {escalation_path}")
                return 2
        except (OSError, ValueError, RuntimeError) as exc:
            print(
                f"External remediation state could not be verified: {exc}",
                file=sys.stderr,
            )
            return 1

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
