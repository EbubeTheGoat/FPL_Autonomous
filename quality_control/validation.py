from __future__ import annotations

import importlib.metadata
import os
import subprocess
import sys
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class GateResult:
    name: str
    passed: bool
    returncode: int | None
    stdout: str
    stderr: str
    error: str | None = None
    tool_version: str = "unavailable"
    duration_seconds: float | None = None
    run_id: str = "unavailable"
    required: bool = True

    @property
    def output(self) -> str:
        return "\n".join(
            part
            for part in (self.stdout, self.stderr, self.error or "")
            if part
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _decode_output(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def run_gate(
    name: str,
    command: list[str],
    timeout_seconds: int = 300,
    *,
    tool_version: str = "unavailable",
    run_id: str = "unavailable",
    required: bool = True,
) -> GateResult:
    """Run one quality gate. Missing tools, timeouts and OS errors are failures."""
    import time

    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
        return GateResult(
            name=name,
            passed=result.returncode == 0,
            returncode=result.returncode,
            stdout=result.stdout or "",
            stderr=result.stderr or "",
            tool_version=tool_version,
            duration_seconds=round(time.monotonic() - started, 3),
            run_id=run_id,
            required=required,
        )
    except FileNotFoundError as exc:
        return GateResult(
            name=name,
            passed=False,
            returncode=None,
            stdout="",
            stderr="",
            error=f"Required command is unavailable: {exc}",
            tool_version=tool_version,
            duration_seconds=round(time.monotonic() - started, 3),
            run_id=run_id,
            required=required,
        )
    except subprocess.TimeoutExpired as exc:
        return GateResult(
            name=name,
            passed=False,
            returncode=None,
            stdout=_decode_output(exc.stdout),
            stderr=_decode_output(exc.stderr),
            error=f"Command timed out after {timeout_seconds} seconds",
            tool_version=tool_version,
            duration_seconds=round(time.monotonic() - started, 3),
            run_id=run_id,
            required=required,
        )
    except OSError as exc:
        return GateResult(
            name=name,
            passed=False,
            returncode=None,
            stdout="",
            stderr="",
            error=f"Could not execute command: {exc}",
            tool_version=tool_version,
            duration_seconds=round(time.monotonic() - started, 3),
            run_id=run_id,
            required=required,
        )


def _tool_version(name: str, command: list[str]) -> str:
    distribution_names = {
        "pyright": "pyright",
        "ruff": "ruff",
        "ruff-format": "ruff",
        "bandit": "bandit",
        "pip-audit": "pip-audit",
        "semgrep": "semgrep",
        "pytest": "pytest",
        "security-tests": "pytest",
    }
    if name == "compileall":
        return sys.version.split()[0]
    distribution = distribution_names.get(name)
    if distribution:
        try:
            return importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            return "unavailable"
    if name == "protected-files":
        return "project-policy-v1"
    executable = command[0] if command else ""
    version_args = (
        [executable, "version"]
        if name == "gitleaks"
        else [executable, "--version"]
    )
    if name in {"gitleaks", "uv-lock-check"}:
        try:
            version_result = subprocess.run(
                version_args,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            version_output = (version_result.stdout or version_result.stderr).strip()
            if version_result.returncode == 0 and version_output:
                return version_output.splitlines()[0]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return "unavailable"


def load_gate_policy(policy_path: str | Path | None = None) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError(
            "PyYAML is required to read quality_control/gate_policy.yaml"
        ) from exc

    path = Path(policy_path) if policy_path else (
        Path(__file__).resolve().parent / "gate_policy.yaml"
    )
    try:
        with path.open("r", encoding="utf-8") as stream:
            policy = yaml.safe_load(stream)
    except yaml.YAMLError as exc:
        raise ValueError(f"Malformed YAML policy: {exc}") from exc

    if not isinstance(policy, dict) or not isinstance(policy.get("gates"), list):
        raise ValueError(f"Invalid gate policy: {path}")
    for index, gate in enumerate(policy["gates"]):
        if (
            not isinstance(gate, dict)
            or not isinstance(gate.get("name"), str)
            or not isinstance(gate.get("command"), list)
            or not gate["command"]
        ):
            raise ValueError(f"Invalid gate definition at index {index}: {path}")
    return policy


def run_validation(
    *,
    policy_path: str | Path | None = None,
    run_id: str | None = None,
) -> list[GateResult]:
    """Execute every configured gate; never stop after the first failure."""
    validation_run_id = run_id or str(uuid.uuid4())
    try:
        policy = load_gate_policy(policy_path)
    except (OSError, RuntimeError, ValueError) as exc:
        return [
            GateResult(
                name="policy-load",
                passed=False,
                returncode=None,
                stdout="",
                stderr="",
                error=f"Unable to load required quality-gate policy: {exc}",
                run_id=validation_run_id,
            )
        ]
    default_timeout = int(policy.get("timeout_seconds", 300))
    results: list[GateResult] = []

    for gate in policy["gates"]:
        name = str(gate["name"])
        raw_command = gate.get("command")
        if not isinstance(raw_command, list) or not raw_command:
            results.append(
                GateResult(
                    name=name,
                    passed=False,
                    returncode=None,
                    stdout="",
                    stderr="",
                    error="Gate policy has no valid command",
                    run_id=validation_run_id,
                    required=bool(gate.get("required", True)),
                )
            )
            continue

        command = [
            str(part).replace("{python}", sys.executable)
            for part in raw_command
        ]
        result = run_gate(
            name,
            command,
            int(gate.get("timeout_seconds", default_timeout)),
        )
        results.append(
            replace(
                result,
                tool_version=_tool_version(name, command),
                run_id=validation_run_id,
                required=bool(gate.get("required", True)),
            )
        )

    return results
