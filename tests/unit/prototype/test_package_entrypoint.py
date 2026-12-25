"""Packaging tests: the prototype must run from a clean checkout.

Covers the gaps found when completing the project: a ``python -m
fpl.prototype`` entrypoint, the prototype's third-party dependencies declared
in ``pyproject.toml`` (they were previously supplied only by an undeclared
provisioned interpreter), and a README documenting how to run it.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_module_entrypoint_shows_help() -> None:
    # The project is not pip-installed (``package = false``); ``src`` on
    # PYTHONPATH is the documented way to run it, matching tests/conftest.py.
    env = {
        **os.environ,
        "PYTHONPATH": str(PROJECT_ROOT / "src")
        + os.pathsep
        + os.environ.get("PYTHONPATH", ""),
    }
    result = subprocess.run(
        [sys.executable, "-m", "fpl.prototype", "--help"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    for command in ("train", "backtest", "plan"):
        assert command in result.stdout


def test_prototype_dependencies_declared() -> None:
    pyproject = tomllib.loads(
        (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    declared = {
        requirement.split(">")[0]
        .split("<")[0]
        .split("=")[0]
        .split("[")[0]
        .strip()
        .lower()
        for requirement in pyproject["project"]["dependencies"]
    }
    for package in ("pandas", "numpy", "xgboost", "pulp"):
        assert package in declared, f"{package} missing from dependencies"


def test_workflow_has_no_hardcoded_team_id() -> None:
    # The team ID is configuration (repo variable / .env), never a literal
    # fallback in the workflow file.
    workflow = (PROJECT_ROOT / ".github" / "workflows" / "fpl-notify.yml").read_text(
        encoding="utf-8"
    )
    assert "vars.FPL_TEAM_ID" in workflow
    assert not re.search(r"vars\.FPL_TEAM_ID\s*\|\|", workflow)


def test_notify_workflow_sends_once_per_gameweek() -> None:
    # GitHub cron is unreliable, so the gate uses a one-sided window plus a
    # per-gameweek cache marker (first run at/after deadline-24h sends).
    workflow = (PROJECT_ROOT / ".github" / "workflows" / "fpl-notify.yml").read_text(
        encoding="utf-8"
    )
    assert "is_due_for_send" in workflow
    assert "actions/cache/restore" in workflow
    assert "actions/cache/save" in workflow
    assert "fpl-notify-sent-" in workflow


def test_readme_documents_how_to_run() -> None:
    readme = PROJECT_ROOT / "README.md"
    assert readme.is_file()
    text = readme.read_text(encoding="utf-8")
    for needle in ("fpl.prototype", "train", "backtest", "plan", "advice only"):
        assert needle in text
