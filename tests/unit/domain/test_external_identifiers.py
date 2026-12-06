from __future__ import annotations

import pytest

from fpl.domain.identity import (
    ExternalIdentifiers,
    InvalidExternalIdentifier,
    MissingExternalIdentifier,
)


def test_identifiers_preserve_provider_mapping() -> None:
    identifiers = ExternalIdentifiers({"fpl": "12", "other": "abc"})

    assert identifiers.require("fpl") == "12"
    assert identifiers.values == {"fpl": "12", "other": "abc"}


def test_identifiers_copy_the_supplied_mapping() -> None:
    supplied = {"fpl": "12"}
    identifiers = ExternalIdentifiers(supplied)

    supplied["fpl"] = "99"

    assert identifiers.require("fpl") == "12"


def test_identifiers_cannot_be_mutated_through_values() -> None:
    identifiers = ExternalIdentifiers({"fpl": "12"})

    with pytest.raises(TypeError):
        identifiers.values["fpl"] = "99"  # type: ignore[index]


def test_blank_provider_is_rejected() -> None:
    with pytest.raises(InvalidExternalIdentifier):
        ExternalIdentifiers({"": "12"})


def test_blank_identifier_is_rejected() -> None:
    with pytest.raises(InvalidExternalIdentifier):
        ExternalIdentifiers({"fpl": "   "})


def test_missing_provider_is_reported() -> None:
    identifiers = ExternalIdentifiers({})

    with pytest.raises(MissingExternalIdentifier):
        identifiers.require("fpl")
