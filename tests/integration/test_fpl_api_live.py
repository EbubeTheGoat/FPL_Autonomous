"""Opt-in live integration check for the official FPL API runtime.

Ordinary test runs never touch the network. Set ``FPL_LIVE_API_INTEGRATION=1``
and ``FPL_API_CONTACT`` to a real operator contact to run this check
deliberately. The check verifies that the reviewed transport and extractor work
against the live endpoint, without making the normal suite depend on it.
"""

from __future__ import annotations

import os

import pytest

from fpl.infrastructure.providers.fpl_api import BOOTSTRAP_STATIC_URL
from fpl.infrastructure.providers.fpl_api_runtime import (
    FplApiRuntime,
    FplApiRuntimeConfig,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("FPL_LIVE_API_INTEGRATION") != "1",
    reason="set FPL_LIVE_API_INTEGRATION=1 to call the live FPL API",
)


def test_the_live_runtime_retrieves_the_official_rule_values() -> None:
    contact = os.environ.get("FPL_API_CONTACT", "").strip()
    if not contact:
        pytest.skip("set FPL_API_CONTACT to the operator contact for the live check")

    with FplApiRuntime(FplApiRuntimeConfig(contact=contact)) as runtime:
        result = runtime.bootstrap_static.retrieve_rule_values()

    assert result.source_url == BOOTSTRAP_STATIC_URL
    assert len(result.values) == 22
    assert result.values["squad.size"] == 15
