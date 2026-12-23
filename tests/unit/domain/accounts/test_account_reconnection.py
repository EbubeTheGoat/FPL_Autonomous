from uuid import uuid4

import pytest

from fpl.domain.accounts import (
    AccountIdentityMismatch,
    AccountStatus,
    AuthenticationRequired,
    FPLAccount,
    User,
)


def _connected_account(owner: User) -> FPLAccount:
    return FPLAccount(id=uuid4(), user_id=owner.id, fpl_team_id=uuid4())


def test_authentication_failure_requires_reauthentication() -> None:
    owner = User(uuid4())
    account = _connected_account(owner)

    account.require_reauthentication()

    assert account.status is AccountStatus.REAUTHENTICATION_REQUIRED


def test_authenticated_operations_are_rejected_when_reauthentication_is_required() -> (
    None
):
    owner = User(uuid4())
    account = _connected_account(owner)
    account.require_reauthentication()

    with pytest.raises(AuthenticationRequired):
        account.require_authenticated()


def test_authenticated_operations_are_allowed_when_connected() -> None:
    owner = User(uuid4())
    account = _connected_account(owner)

    account.require_authenticated()

    assert account.status is AccountStatus.CONNECTED


def test_reconnecting_the_same_fpl_identity_restores_the_connection() -> None:
    owner = User(uuid4())
    account = _connected_account(owner)
    original_id = account.id
    original_team_id = account.fpl_team_id
    account.require_reauthentication()

    account.reconnect(original_id)

    assert account.id == original_id
    assert account.fpl_team_id == original_team_id
    assert account.status is AccountStatus.CONNECTED
    account.require_authenticated()


def test_reconnecting_with_a_different_fpl_identity_is_rejected() -> None:
    owner = User(uuid4())
    account = _connected_account(owner)
    original_id = account.id
    original_team_id = account.fpl_team_id
    account.require_reauthentication()

    with pytest.raises(AccountIdentityMismatch):
        account.reconnect(uuid4())

    assert account.id == original_id
    assert account.fpl_team_id == original_team_id
    assert account.status is AccountStatus.REAUTHENTICATION_REQUIRED
