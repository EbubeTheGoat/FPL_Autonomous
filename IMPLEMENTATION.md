# Implementation Status

## Current phase

Quality-control infrastructure baseline for the FPL autonomous system.

## Verified complete

- Validation runner with explicit failures for missing commands, timeouts and non-zero exits.
- Configured gates for compilation, Pyright, pytest, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, lockfile consistency and protected-file checks.
- Structured diagnostics with scanner metadata extraction and common-secret redaction.
- Three-attempt remediation counter with HMAC-signed persistent state support.
- Human-escalation report generation.
- Protected-file checks, including modified/deleted existing tests; new test files can be added without changing existing assertions.
- CLI validation entry point at `python -m scripts.validate`.
- GitHub Actions workflow, Dependabot configuration and local Semgrep/Gitleaks configuration.
- Separate external controller package is supplied alongside this project archive. It must be extracted outside the coding agent's writable workspace.

## Verification evidence

- Project test suite: 37 passed.
- External controller tests: 9 passed.
- Python compileall: passed.
- `uv lock --check`: passed.
- Configuration files parsed successfully.

Pyright, Ruff, Bandit, Semgrep, Gitleaks and pip-audit were not all available in the build environment used to prepare this archive. The validation runner correctly reports unavailable required tools as failures; those gates have not been certified as passing.

## Limitations and required setup

- `src/` is currently empty in the supplied project archive. Application-level authentication, authorization, SQL-injection, rate-limit and FPL execution-security tests cannot be meaningfully implemented until those application components exist.
- `requirements-qc.txt` defines the quality-tool dependencies separately from application dependencies. The existing `uv.lock` remains consistent, but the tool requirements are not yet fully hash-locked. Regenerate a fully resolved tool lock when package-index access is available.
- Install the quality tools and Gitleaks before expecting the complete local validation run to pass.
- Extract `FPL_QC_CONTROLLER` outside the project and restrict its state directory with OS permissions. HMAC signing detects tampering but does not prevent deletion or rollback if the coding agent can access the state directory.
- Configure the GitHub Environment `protected-change-approval` with required reviewers.
- Configure branch protection to require pull requests, human review, and the `quality` status check; prevent direct pushes and bypass by the coding agent.
- Enable Dependabot and verify its first update run.

## Next steps

1. Install `requirements-qc.txt` into the project's `.venv` and install Gitleaks.
2. Run the external controller against the real Git repository.
3. Configure GitHub Environment reviewers and branch protection.
4. Add the FPL application implementation under `src/`, then add application-specific security and domain-invariant tests.
