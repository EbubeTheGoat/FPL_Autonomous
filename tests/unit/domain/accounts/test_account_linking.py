from uuid import uuid4

import pytest

from fpl.domain.accounts import (
    AccountAlreadyLinked,
    AccountOwnershipError,
    AccountStatus,
    FPLAccount,
    User,
)


def _set_attribute(instance: object, name: str, value: object) -> None:
    setattr(instance, name, value)


def _account_for(user: User) -> FPLAccount:
    return FPLAccount(id=uuid4(), user_id=user.id, fpl_team_id=uuid4())


def test_new_user_has_no_linked_fpl_account() -> None:
    user = User(uuid4())

    assert user.account_id is None


def test_linking_account_associates_it_with_the_user() -> None:
    user = User(uuid4())
    account = _account_for(user)

    user.link_account(account)

    assert user.account_id == account.id


def test_account_retains_its_team_and_owner_identity() -> None:
    user = User(uuid4())
    account_id = uuid4()
    team_id = uuid4()
    account = FPLAccount(id=account_id, user_id=user.id, fpl_team_id=team_id)

    assert account.id == account_id
    assert account.user_id == user.id
    assert account.fpl_team_id == team_id


def test_linking_the_same_account_twice_preserves_one_association() -> None:
    user = User(uuid4())
    account = _account_for(user)

    user.link_account(account)
    user.link_account(account)

    assert user.account_id == account.id


def test_linking_a_different_account_is_rejected() -> None:
    user = User(uuid4())
    original = _account_for(user)
    replacement = _account_for(user)
    user.link_account(original)

    with pytest.raises(AccountAlreadyLinked):
        user.link_account(replacement)

    assert user.account_id == original.id


def test_linking_an_account_owned_by_another_user_is_rejected() -> None:
    user = User(uuid4())
    other_user = User(uuid4())
    foreign_account = _account_for(other_user)

    with pytest.raises(AccountOwnershipError):
        user.link_account(foreign_account)

    assert user.account_id is None


def test_account_identity_cannot_be_mutated_after_linking() -> None:
    user = User(uuid4())
    account = _account_for(user)
    user.link_account(account)
    original_id = account.id
    original_user_id = account.user_id
    original_team_id = account.fpl_team_id

    with pytest.raises(AttributeError):
        _set_attribute(account, "id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(account, "user_id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(account, "fpl_team_id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(account, "status", AccountStatus.REAUTHENTICATION_REQUIRED)

    assert account.id == original_id
    assert account.user_id == original_user_id
    assert account.fpl_team_id == original_team_id
    assert user.account_id == original_id


def test_user_identity_and_account_link_cannot_be_mutated_directly() -> None:
    user = User(uuid4())
    account = _account_for(user)
    user.link_account(account)
    original_user_id = user.id
    original_account_id = user.account_id

    with pytest.raises(AttributeError):
        _set_attribute(user, "id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(user, "account_id", uuid4())

    assert user.id == original_user_id
    assert user.account_id == original_account_id
