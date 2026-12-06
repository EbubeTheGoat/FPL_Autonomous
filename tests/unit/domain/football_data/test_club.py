from __future__ import annotations

from uuid import uuid4

import pytest

from fpl.domain.football_data import Club, InvalidClub
from fpl.domain.identity import ExternalIdentifiers, MissingExternalIdentifier


def test_club_preserves_identity_name_and_external_identifiers() -> None:
    club_id = uuid4()
    club = Club(
        id=club_id,
        name="Arsenal",
        external_ids=ExternalIdentifiers({"fpl": "1"}),
    )

    assert club.id == club_id
    assert club.name == "Arsenal"
    assert club.external_ids.require("fpl") == "1"


def test_club_name_must_not_be_blank() -> None:
    with pytest.raises(InvalidClub):
        Club(
            id=uuid4(),
            name="   ",
            external_ids=ExternalIdentifiers({"fpl": "1"}),
        )


def test_club_requires_an_fpl_external_identifier() -> None:
    with pytest.raises(MissingExternalIdentifier):
        Club(
            id=uuid4(),
            name="Arsenal",
            external_ids=ExternalIdentifiers({"other": "arsenal"}),
        )
