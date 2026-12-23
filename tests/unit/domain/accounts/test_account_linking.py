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


def _account_for(owner: User) -> FPLAccount:
    return FPLAccount(id=uuid4(), user_id=owner.id, fpl_team_id=uuid4())


def test_new_owner_has_no_linked_fpl_account() -> None:
    owner = User(uuid4())

    assert owner.account_id is None


def test_linking_account_associates_it_with_the_owner() -> None:
    owner = User(uuid4())
    account = _account_for(owner)

    owner.link_account(account)

    assert owner.account_id == account.id


def test_account_retains_its_team_and_owner_identity() -> None:
    owner = User(uuid4())
    account_id = uuid4()
    team_id = uuid4()
    account = FPLAccount(id=account_id, user_id=owner.id, fpl_team_id=team_id)

    assert account.id == account_id
    assert account.user_id == owner.id
    assert account.fpl_team_id == team_id


def test_linking_the_same_account_twice_preserves_one_association() -> None:
    owner = User(uuid4())
    account = _account_for(owner)

    owner.link_account(account)
    owner.link_account(account)

    assert owner.account_id == account.id


def test_linking_a_different_account_is_rejected() -> None:
    """BR-003: the owner cannot silently replace the connected account."""
    owner = User(uuid4())
    original = _account_for(owner)
    replacement = _account_for(owner)
    owner.link_account(original)

    with pytest.raises(AccountAlreadyLinked):
        owner.link_account(replacement)

    assert owner.account_id == original.id


def test_linking_an_account_not_owned_by_the_application_owner_is_rejected() -> None:
    owner = User(uuid4())
    foreign_account = FPLAccount(id=uuid4(), user_id=uuid4(), fpl_team_id=uuid4())

    with pytest.raises(AccountOwnershipError):
        owner.link_account(foreign_account)

    assert owner.account_id is None


def test_account_identity_cannot_be_mutated_after_linking() -> None:
    owner = User(uuid4())
    account = _account_for(owner)
    owner.link_account(account)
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
    assert owner.account_id == original_id


def test_owner_identity_and_account_link_cannot_be_mutated_directly() -> None:
    owner = User(uuid4())
    account = _account_for(owner)
    owner.link_account(account)
    original_user_id = owner.id
    original_account_id = owner.account_id

    with pytest.raises(AttributeError):
        _set_attribute(owner, "id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(owner, "account_id", uuid4())

    assert owner.id == original_user_id
    assert owner.account_id == original_account_id
