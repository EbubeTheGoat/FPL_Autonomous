from __future__ import annotations

import math

import pytest

from fpl.infrastructure.http import (
    APPLICATION_NAME,
    APPLICATION_VERSION,
    DEFAULT_USER_AGENT,
    RetryPolicy,
    TimeoutPolicy,
    build_user_agent,
)


def test_timeout_defaults_document_the_initial_policy() -> None:
    policy = TimeoutPolicy()

    assert policy.connect == 5.0
    assert policy.read == 10.0
    assert policy.write == 10.0
    assert policy.pool == 5.0


@pytest.mark.parametrize(
    "field",
    ["connect", "read", "write", "pool"],
)
@pytest.mark.parametrize("value", [0.0, -1.0, math.nan, math.inf])
def test_timeouts_must_be_finite_and_positive(field: str, value: float) -> None:
    with pytest.raises(ValueError):
        TimeoutPolicy(**{field: value})


def test_timeouts_reject_booleans() -> None:
    with pytest.raises(ValueError):
        TimeoutPolicy(connect=True)  # pyright: ignore[reportArgumentType]


def test_retry_defaults_document_the_initial_policy() -> None:
    policy = RetryPolicy()

    assert policy.max_attempts == 3
    assert policy.base_delay_seconds == 0.5
    assert policy.max_delay_seconds == 8.0
    assert policy.jitter_fraction == 0.25


@pytest.mark.parametrize("attempts", [0, -1, True, 1.5])
def test_retry_max_attempts_must_be_a_positive_integer(attempts: object) -> None:
    with pytest.raises(ValueError):
        RetryPolicy(
            max_attempts=attempts,  # pyright: ignore[reportArgumentType]
        )


def test_retry_delays_must_be_positive_and_ordered() -> None:
    with pytest.raises(ValueError):
        RetryPolicy(base_delay_seconds=0.0)
    with pytest.raises(ValueError):
        RetryPolicy(base_delay_seconds=2.0, max_delay_seconds=1.0)


@pytest.mark.parametrize("jitter", [-0.01, 1.01, math.nan])
def test_retry_jitter_must_be_a_fraction(jitter: float) -> None:
    with pytest.raises(ValueError):
        RetryPolicy(jitter_fraction=jitter)


def test_retry_delay_grows_exponentially_without_jitter() -> None:
    policy = RetryPolicy(base_delay_seconds=0.5, jitter_fraction=0.0)

    assert policy.delay_for(completed_attempts=1, retry_after=None, jitter=0.0) == 0.5
    assert policy.delay_for(completed_attempts=2, retry_after=None, jitter=0.0) == 1.0
    assert policy.delay_for(completed_attempts=3, retry_after=None, jitter=0.0) == 2.0


def test_retry_delay_is_capped() -> None:
    policy = RetryPolicy(
        base_delay_seconds=1.0,
        max_delay_seconds=3.0,
        jitter_fraction=0.0,
    )

    assert policy.delay_for(completed_attempts=10, retry_after=None, jitter=0.0) == 3.0


def test_retry_delay_applies_bounded_jitter() -> None:
    policy = RetryPolicy(
        base_delay_seconds=1.0,
        max_delay_seconds=10.0,
        jitter_fraction=0.25,
    )

    assert policy.delay_for(completed_attempts=1, retry_after=None, jitter=1.0) == 1.25
    assert policy.delay_for(completed_attempts=1, retry_after=None, jitter=-1.0) == 0.75
    assert policy.delay_for(completed_attempts=1, retry_after=None, jitter=0.0) == 1.0


def test_retry_after_overrides_the_exponential_delay() -> None:
    policy = RetryPolicy(
        base_delay_seconds=0.5,
        max_delay_seconds=8.0,
        jitter_fraction=0.25,
    )

    assert policy.delay_for(completed_attempts=1, retry_after=2.0, jitter=1.0) == 2.0


def test_retry_after_is_capped_and_never_negative() -> None:
    policy = RetryPolicy(max_delay_seconds=3.0, jitter_fraction=0.0)

    assert policy.delay_for(completed_attempts=1, retry_after=99.0, jitter=0.0) == 3.0
    assert policy.delay_for(completed_attempts=1, retry_after=-5.0, jitter=0.0) == 0.0


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_transient_statuses_are_retryable(status: int) -> None:
    assert RetryPolicy().should_retry_status(status)


@pytest.mark.parametrize("status", [200, 201, 204, 301, 400, 401, 403, 404, 422])
def test_other_statuses_are_not_retried(status: int) -> None:
    assert not RetryPolicy().should_retry_status(status)


def test_default_user_agent_identifies_the_application() -> None:
    assert DEFAULT_USER_AGENT == f"{APPLICATION_NAME}/{APPLICATION_VERSION}"
    assert "Mozilla" not in DEFAULT_USER_AGENT
    assert "Chrome" not in DEFAULT_USER_AGENT


def test_user_agent_can_include_a_contact() -> None:
    assert (
        build_user_agent(contact="ops@example.test")
        == f"{APPLICATION_NAME}/{APPLICATION_VERSION} (ops@example.test)"
    )


@pytest.mark.parametrize("contact", ["", "   ", "ops@example.test\r\nX-Evil: 1"])
def test_user_agent_rejects_a_blank_or_injected_contact(contact: str) -> None:
    with pytest.raises(ValueError):
        build_user_agent(contact=contact)
