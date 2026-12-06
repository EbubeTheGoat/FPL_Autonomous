from __future__ import annotations

import os

import pytest
from tests.support.qc_environment import (
    PROTECTED_CHANGE_APPROVAL_ENV,
    clear_protected_change_approval,
)


def test_the_approval_flag_is_not_present_in_the_test_process() -> None:
    # The controller sets this flag for its protected-files gate. If the
    # conftest isolation is removed, the project's tamper-detection tests would
    # silently accept protected changes during a controller run.
    assert PROTECTED_CHANGE_APPROVAL_ENV not in os.environ


def test_the_isolation_removes_an_approval_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(PROTECTED_CHANGE_APPROVAL_ENV, "approved")

    clear_protected_change_approval()

    assert PROTECTED_CHANGE_APPROVAL_ENV not in os.environ
