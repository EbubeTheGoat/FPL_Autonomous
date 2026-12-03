from __future__ import annotations

import fnmatch
import os
import subprocess
from pathlib import Path

from quality_control.validation import GateResult


PROTECTED_PATTERNS = (
    "QUALITY_CONTROL.md",
    "AGENTS.md",
    "ARCHITECTURE.md",
    "DOMAIN.md",
    "BUSINESS_RULES.md",
    "CONTRACTS.md",
    "USE_CASES.md",
    "TESTING.md",
    "pyproject.toml",
    "uv.lock",
    "requirements-qc.txt",
    "quality_control/**",
    "scripts/validate.py",
    ".github/workflows/**",
    ".github/dependabot.yml",
    ".github/CODEOWNERS",
    ".semgrep/**",
    ".gitleaks.toml",
)

WRITABLE_EXCEPTIONS = (
    "IMPLEMENTATION.md",
    "docs/DECISIONS/*.md",
)


def _normalise(path: str) -> str:
    normalised = path.replace("\\", "/")
    return normalised[2:] if normalised.startswith("./") else normalised


def _is_protected(path: str) -> bool:
    normalised = _normalise(path)
    if any(fnmatch.fnmatchcase(normalised, pattern) for pattern in WRITABLE_EXCEPTIONS):
        return False
    return any(
        fnmatch.fnmatchcase(normalised, pattern)
        for pattern in PROTECTED_PATTERNS
    )


def _changed_paths(
    repo_root: Path,
    base_ref: str | None,
    head_ref: str | None,
) -> list[tuple[str, str]]:
    if base_ref and head_ref:
        revision = f"{base_ref}...{head_ref}"
        diff_args = ["git", "diff", "--name-status", "--find-renames", revision]
    else:
        diff_args = ["git", "diff", "--name-status", "--find-renames", "HEAD"]

    diff = subprocess.run(
        diff_args,
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if diff.returncode != 0:
        raise RuntimeError(diff.stderr.strip() or "Unable to inspect Git changes")

    changes: set[tuple[str, str]] = set()
    for line in diff.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            status = parts[0]
            changes.update((status, path) for path in parts[1:])

    # Include untracked files locally; CI diffs include committed changes.
    if not (base_ref and head_ref):
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if untracked.returncode == 0:
            changes.update(("A", path) for path in untracked.stdout.splitlines())
    return sorted((status, path) for status, path in changes if path)


def check_protected_changes(
    repo_root: str | Path = ".",
    *,
    base_ref: str | None = None,
    head_ref: str | None = None,
    approved_paths: set[str] | None = None,
) -> GateResult:
    root = Path(repo_root).resolve()
    run_id = os.environ.get("QC_RUN_ID", "unavailable")
    try:
        is_repo = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if is_repo.returncode != 0 or is_repo.stdout.strip() != "true":
            raise RuntimeError(
                "Git repository metadata is unavailable; "
                "protected-file check cannot run"
            )

        changed = _changed_paths(root, base_ref, head_ref)
        protected = [
            path
            for status, path in changed
            if _is_protected(path)
            or (
                path.startswith("tests/")
                and path.endswith(".py")
                and not status.startswith("A")
            )
        ]
        externally_approved = (
            os.environ.get("QC_PROTECTED_CHANGE_APPROVAL") == "approved"
        )
        approved = {_normalise(path) for path in (approved_paths or set())}
        unauthorized = (
            []
            if externally_approved
            else [path for path in protected if _normalise(path) not in approved]
        )

        if unauthorized:
            return GateResult(
                name="protected-files",
                passed=False,
                returncode=1,
                stdout="",
                stderr=(
                    "Unauthorized protected-file changes detected:\\n"
                    + "\\n".join(unauthorized)
                ),
                run_id=run_id,
            )
        return GateResult(
            name="protected-files",
            passed=True,
            returncode=0,
            stdout="No unauthorized protected-file changes detected",
            stderr="",
            run_id=run_id,
        )
    except (OSError, RuntimeError) as exc:
        return GateResult(
            name="protected-files",
            passed=False,
            returncode=None,
            stdout="",
            stderr="",
            error=str(exc),
            run_id=run_id,
        )


def main() -> int:
    base_ref = os.environ.get("QC_BASE_REF")
    head_ref = os.environ.get("QC_HEAD_REF")
    result = check_protected_changes(
        ".",
        base_ref=base_ref,
        head_ref=head_ref,
        approved_paths=None,
    )
    print(
        result.stdout
        or result.stderr
        or result.error
        or "Protected-file check failed"
    )
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
