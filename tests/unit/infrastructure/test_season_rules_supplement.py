from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tests.unit.domain.football_data.test_season_rules_metadata import rules_2026_27

from fpl.application.season_rules import assemble_season_rules
from fpl.infrastructure.providers.season_rules_supplement import (
    DEFAULT_SUPPLEMENT_PATH,
    InvalidSeasonRulesSupplement,
    SupplementBundleError,
    load_2026_27_supplement,
    load_season_rules_supplement,
)

DERIVED_FIELDS = {
    "lineup.defender_max",
    "lineup.midfielder_min",
    "lineup.midfielder_max",
    "lineup.forward_max",
    "lineup.bench_size",
    "lineup.bench_goalkeepers",
    "lineup.bench_outfield",
    "scoring.clean_sheet_forward",
}


def valid_document() -> dict[str, Any]:
    document = json.loads(DEFAULT_SUPPLEMENT_PATH.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def fields_of(document: dict[str, Any]) -> dict[str, Any]:
    fields = document["fields"]
    assert isinstance(fields, dict)
    return fields


def field_entry(document: dict[str, Any], path: str) -> dict[str, Any]:
    entry = fields_of(document)[path]
    assert isinstance(entry, dict)
    return entry


def write_document(tmp_path: Path, document: object) -> Path:
    path = tmp_path / "supplement.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_the_reviewed_bundle_matches_the_verified_rules() -> None:
    bundle = load_2026_27_supplement()

    assert bundle.season == "2026/27"
    assert bundle.rules == rules_2026_27()


def test_the_bundle_records_review_metadata() -> None:
    bundle = load_2026_27_supplement()

    assert bundle.version == 1
    assert bundle.retrieved_at == datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    assert bundle.reviewed_by.strip()
    assert bundle.review_note.strip()


def test_the_bundle_cites_the_official_rules_and_faq_sources() -> None:
    bundle = load_2026_27_supplement()

    assert set(bundle.sources) == {"rules", "faqs"}
    assert all(
        url.startswith("https://fantasy.premierleague.com/en/help/")
        for url in bundle.sources.values()
    )


def test_every_rule_field_has_one_evidence_entry() -> None:
    bundle = load_2026_27_supplement()
    expected = {
        entry.field for entry in assemble_season_rules(bundle.rules, {}).provenance
    }

    assert set(bundle.fields) == expected
    assert len(bundle.fields) == 60
    for path, entry in bundle.fields.items():
        assert entry.path == path
        assert entry.source_url in bundle.sources.values()
        assert entry.evidence.strip()


def test_derived_fields_record_their_official_basis() -> None:
    bundle = load_2026_27_supplement()

    derived = {
        path for path, entry in bundle.fields.items() if entry.derivation is not None
    }
    assert derived == DERIVED_FIELDS
    for path in DERIVED_FIELDS:
        entry = bundle.fields[path]
        assert entry.derived
        assert entry.derivation is not None
        assert entry.derivation.strip()
    for path, entry in bundle.fields.items():
        if path not in DERIVED_FIELDS:
            assert not entry.derived
            assert entry.derivation is None


def test_the_default_loader_reads_the_same_packaged_bundle() -> None:
    assert load_season_rules_supplement() == load_2026_27_supplement()


def test_a_missing_bundle_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(SupplementBundleError):
        load_season_rules_supplement(tmp_path / "missing.json")


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "supplement.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(InvalidSeasonRulesSupplement):
        load_season_rules_supplement(path)


def test_a_non_object_document_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InvalidSeasonRulesSupplement):
        load_season_rules_supplement(write_document(tmp_path, []))


@pytest.mark.parametrize(
    "key",
    [
        "season",
        "version",
        "retrieved_at",
        "reviewed_by",
        "review_note",
        "sources",
        "fields",
    ],
)
def test_missing_document_metadata_is_rejected(tmp_path: Path, key: str) -> None:
    document = valid_document()
    del document[key]

    with pytest.raises(InvalidSeasonRulesSupplement):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_missing_rule_field_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    del fields_of(document)["squad.size"]

    with pytest.raises(InvalidSeasonRulesSupplement, match="squad.size"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_an_unknown_rule_field_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    fields_of(document)["squad.unknown"] = dict(field_entry(document, "squad.size"))

    with pytest.raises(InvalidSeasonRulesSupplement, match="squad.unknown"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_an_unknown_source_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    field_entry(document, "squad.size")["source"] = "unknown"

    with pytest.raises(InvalidSeasonRulesSupplement, match="source"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_blank_evidence_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    field_entry(document, "squad.size")["evidence"] = "   "

    with pytest.raises(InvalidSeasonRulesSupplement, match="evidence"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_non_boolean_derived_flag_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    field_entry(document, "squad.size")["derived"] = "yes"

    with pytest.raises(InvalidSeasonRulesSupplement, match="derived"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_derived_field_without_a_derivation_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    entry = field_entry(document, "lineup.bench_size")
    entry["derived"] = True
    entry.pop("derivation", None)

    with pytest.raises(InvalidSeasonRulesSupplement, match="derivation"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_non_derived_field_with_a_derivation_is_rejected(
    tmp_path: Path,
) -> None:
    document = valid_document()
    field_entry(document, "squad.size")["derivation"] = "Derived from nowhere"

    with pytest.raises(InvalidSeasonRulesSupplement, match="derivation"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_wrong_value_type_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    field_entry(document, "squad.size")["value"] = "15"

    with pytest.raises(InvalidSeasonRulesSupplement):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_non_positive_version_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    document["version"] = 0

    with pytest.raises(InvalidSeasonRulesSupplement, match="version"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_a_naive_retrieval_time_is_rejected(tmp_path: Path) -> None:
    document = valid_document()
    document["retrieved_at"] = "2026-12-05T10:00:00"

    with pytest.raises(InvalidSeasonRulesSupplement, match="retrieved_at"):
        load_season_rules_supplement(write_document(tmp_path, document))


@pytest.mark.parametrize(
    "url",
    [
        "http://fantasy.premierleague.com/en/help/rules",
        "ftp://fantasy.premierleague.com/en/help/rules",
        "not a url",
    ],
)
def test_a_non_https_source_url_is_rejected(tmp_path: Path, url: str) -> None:
    document = valid_document()
    sources = document["sources"]
    assert isinstance(sources, dict)
    sources["rules"] = url

    with pytest.raises(InvalidSeasonRulesSupplement, match="source"):
        load_season_rules_supplement(write_document(tmp_path, document))


def test_the_2026_27_loader_rejects_a_different_season(tmp_path: Path) -> None:
    document = valid_document()
    document["season"] = "2025/26"

    with pytest.raises(InvalidSeasonRulesSupplement, match="season"):
        load_2026_27_supplement(write_document(tmp_path, document))
