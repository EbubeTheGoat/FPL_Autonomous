from __future__ import annotations

from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    InvalidPlayer,
    InvalidSeason,
    Player,
    Season,
)
from fpl.domain.identity import ExternalIdentifiers, MissingExternalIdentifier


def test_season_preserves_identity_and_label() -> None:
    season_id = uuid4()
    season = Season(id=season_id, label="2026/27")

    assert season.id == season_id
    assert season.label == "2026/27"


def test_season_label_must_not_be_blank() -> None:
    with pytest.raises(InvalidSeason):
        Season(id=uuid4(), label="   ")


def test_player_preserves_identity_name_and_external_identifiers() -> None:
    player_id = uuid4()
    player = Player(
        id=player_id,
        name="Bukayo Saka",
        external_ids=ExternalIdentifiers({"fpl": "19"}),
    )

    assert player.id == player_id
    assert player.name == "Bukayo Saka"
    assert player.external_ids.require("fpl") == "19"


def test_player_name_must_not_be_blank() -> None:
    with pytest.raises(InvalidPlayer):
        Player(
            id=uuid4(),
            name="",
            external_ids=ExternalIdentifiers({"fpl": "19"}),
        )


def test_player_requires_an_fpl_external_identifier() -> None:
    with pytest.raises(MissingExternalIdentifier):
        Player(
            id=uuid4(),
            name="Bukayo Saka",
            external_ids=ExternalIdentifiers({"other": "saka"}),
        )
