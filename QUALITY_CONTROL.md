# QUALITY_CONTROL.md

# QUALITY GATES SPECIFICATION

Version: 1.0  
Status: Draft  
Purpose: Independently validate all code produced or modified by AI coding agents.

## 1. Core Principles

1. All application changes must pass the required quality gates.
2. Tests must be written before implementation.
3. Quality gates must execute independently of the coding agent.
4. The coding agent cannot modify, disable or bypass quality-control mechanisms.
5. Failed gates must produce actionable diagnostic reports.
6. The maximum number of automated repair attempts is THREE.
7. Unresolved failures must be escalated to a human.
8. A failed, skipped or unavailable required gate must never be treated as a pass.

## 2. Required Quality Gates

### 2.1 Compiler and Syntax Checks
Tool: Python compileall

Requirements:
- Detect Python syntax errors.
- Run against relevant application source.
- Fail validation if compilation fails.

### 2.2 Type Checking
Tool: Pyright

Requirements:
- Detect type inconsistencies.
- Detect incompatible function arguments.
- Detect invalid return types.
- Enforce the configured type-checking policy.

### 2.3 Automated Testing
Tool: pytest

Requirements:
- Tests must be written before implementation.
- Use deterministic, fixed test inputs where appropriate.
- Test normal behaviour, edge cases and invalid inputs.
- Verify domain invariants and business rules.
- Never delete or weaken existing tests to obtain a passing result without human approval.
- Refactoring test helpers or adding new test cases is permitted provided existing assertions and expected behaviours remain intact.

### 2.4 Linting and Formatting
Tool: Ruff

Requirements:
- Enforce configured lint rules.
- Detect unused imports and variables.
- Detect configured code-quality violations.
- Enforce consistent formatting.
- Fail validation on unresolved required violations.

### 2.5 Secret Scanning
Tool: Gitleaks

Requirements:
- Scan source code and relevant Git changes.
- Detect exposed credentials, tokens and API keys.
- Never expose actual secret values in diagnostic reports.
- Fail validation when confirmed secrets are detected.

### 2.6 Software Composition Analysis
Tools: pip-audit, Dependabot

Requirements:
- Detect known vulnerable dependencies.
- Verify dependency consistency.
- Use the committed lockfile for reproducible installations.
- Dependency changes require human authorization.
- Do not silently update dependency versions to resolve unrelated failures.

### 2.7 Security Analysis and Tests
Tools: Bandit, Semgrep and pytest security tests.

Requirements:
- Detect configured insecure Python patterns.
- Test authentication and authorization requirements.
- Test input validation.
- Test SQL injection protections.
- Test rate limiting and sensitive-data exposure.
- Verify relevant domain-specific security constraints.

## 3. Standard Failure Diagnostics

Every failed gate must generate a structured report containing:

- Gate name.
- Tool name and version.
- Rule ID or error code, where available.
- Severity.
- File path, where available.
- Line and column number, where available.
- Error description.
- Failing assertion, where applicable.
- Raw diagnostic output.
- Execution exit code.
- Timestamp and validation run ID.

Missing diagnostic fields must be represented as unavailable rather than invented.

Raw logs must be preserved. Secrets and sensitive credential values must be redacted.

## 4. Automated Repair Policy

Maximum automated repair attempts: THREE.

Workflow:

1. Execute all required quality gates.
2. Collect failed gate diagnostics.
3. Send structured diagnostics and relevant raw logs to the coding agent.
4. Allow the agent to investigate and repair authorized application code.
5. Rerun the required validation suite.
6. Repeat until all gates pass or the retry limit is exhausted.

Additional rules:

- The retry counter must be maintained outside the agent's writable workspace.
- The agent cannot reset the retry counter.
- The agent cannot disable a failing gate.
- The agent cannot alter expected test outcomes or weaken assertions to accommodate incorrect implementation.
- A new repair attempt must use updated diagnostics.
- A gate execution failure must not be interpreted as success.

## 5. Human Escalation

When all three repair attempts fail:

1. Stop automated remediation.
2. Prevent further autonomous modifications to the affected task.
3. Generate a human intervention report.
4. Attach raw logs from all attempts.
5. Include structured diagnostic reports.
6. Include relevant Git diffs.
7. Include failing assertions and rule IDs.
8. Include the agent's attempted fixes and explanations.
9. Require explicit human authorization before resuming.

The task must not be marked complete or merged.

## 6. Protected Files and Configurations

The coding agent must not independently modify:

- Quality gate configurations (`QUALITY_CONTROL.md` and tool configs).
- Validation scripts.
- Diagnostic collection scripts.
- Remediation controller.
- Escalation mechanisms.
- Git hooks.
- CI/CD workflows.
- Dependency lockfile.
- Security policies.
- Agent instructions (`AGENTS.md`).
- Architecture documentation (`ARCHITECTURE.md`).
- Domain documentation (`DOMAIN.md`).
- Business rules documentation (`BUSINESS_RULES.md`).
- Contracts documentation (`CONTRACTS.md`).
- Use cases documentation (`USE_CASES.md`).
- Testing strategy documentation (`TESTING.md`).

Protected-file modifications, deletions, renames or permission changes must trigger an independent policy violation and fail the build.

### Explicitly Writable Project Records

The following tracking and decision files are **excluded** from the protected-file restriction and may be created or updated by the coding agent in accordance with `AGENTS.md`:

- `IMPLEMENTATION.md` (persistent implementation progress record).
- `docs/DECISIONS/*.md` (Architecture Decision Records, subject to user approval before marking significant decisions as `Accepted`).

Human-authorized changes to protected specification files must follow a separate approval process.

## 7. Validation Requirements

A task is eligible for human review only when:

- All required quality gates pass.
- No protected-file violations exist.
- Required tests pass.
- Dependency checks pass.
- Security checks pass.
- No unresolved validation failures remain.

Passing automated checks does not automatically authorize production deployment.

## 8. Independence and Enforcement

The quality-control controller must operate outside the coding agent's writable scope.

The controller must:

- Execute tools independently.
- Verify exit codes.
- Preserve diagnostic evidence.
- Enforce the retry limit.
- Enforce protected-file policies.
- Control escalation.
- Prevent unauthorized bypasses.

GitHub Actions or an equivalent external CI environment must independently repeat the required checks before changes can be merged.

## 9. Change Management

Changes to this specification require human approval.

The coding agent may propose improvements but cannot independently authorize or implement changes to quality-control policies.