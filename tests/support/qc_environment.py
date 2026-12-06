"""Test-process isolation for external quality-control approval flags.

The external controller sets ``QC_PROTECTED_CHANGE_APPROVAL`` so its own
protected-files gate can accept a human-approved change. That approval must not
change how the project's tamper-detection tests behave, so the pytest process
removes its inherited copy before collecting tests.
"""

from __future__ import annotations

import os

PROTECTED_CHANGE_APPROVAL_ENV = "QC_PROTECTED_CHANGE_APPROVAL"


def clear_protected_change_approval() -> None:
    """Remove the controller's protected-change approval from this process."""
    os.environ.pop(PROTECTED_CHANGE_APPROVAL_ENV, None)
