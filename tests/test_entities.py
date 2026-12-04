from types import SimpleNamespace

import pytest

import withings_bridge.entities as entities
from withings_bridge.entities import (
    DIAGNOSTIC_ENTITIES,
    ENTITY_DEFINITIONS,
    GENERAL_MEASUREMENTS,
    SEGMENT_MEASUREMENTS,
    validate_entity_definitions,
)


def test_entity_definitions_are_valid() -> None:
    validate_entity_definitions()


def test_total_entity_count() -> None:
    assert len(ENTITY_DEFINITIONS) == 32


def test_general_measurement_count() -> None:
    assert len(GENERAL_MEASUREMENTS) == 13


def test_segment_measurement_count() -> None:
    assert len(SEGMENT_MEASUREMENTS) == 15


def test_diagnostic_entity_count() -> None:
    assert len(DIAGNOSTIC_ENTITIES) == 4


def test_entity_keys_are_unique() -> None:
    keys = [entity.key for entity in ENTITY_DEFINITIONS]
    assert len(keys) == len(set(keys))


def test_entity_unique_ids_are_unique() -> None:
    unique_ids = [entity.unique_id for entity in ENTITY_DEFINITIONS]
    assert len(unique_ids) == len(set(unique_ids))


def test_segment_positions_are_complete() -> None:
    expected_positions = {2, 3, 10, 11, 12}

    for measurement_type in (173, 174, 175):
        positions = {
            entity.position_code
            for entity in SEGMENT_MEASUREMENTS
            if entity.measurement_type == measurement_type
        }

        assert positions == expected_positions


def test_segment_measurements_are_not_aggregated() -> None:
    assert len(SEGMENT_MEASUREMENTS) == 15

    keys = {(entity.measurement_type, entity.position_code) for entity in SEGMENT_MEASUREMENTS}

    assert len(keys) == 15


def test_validate_entity_count_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(entities, "ENTITY_DEFINITIONS", ())

    with pytest.raises(ValueError, match="Expected 32 entities"):
        validate_entity_definitions()


def test_validate_duplicate_unique_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definitions = list(ENTITY_DEFINITIONS)
    definitions[-1] = definitions[0]

    monkeypatch.setattr(
        entities,
        "ENTITY_DEFINITIONS",
        tuple(definitions),
    )

    with pytest.raises(ValueError, match="Duplicate entity unique IDs"):
        validate_entity_definitions()


def test_validate_duplicate_entity_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definitions = tuple(
        SimpleNamespace(
            key=f"key_{index}",
            unique_id=f"unique_{index}",
            entity_id="sensor.duplicate" if index < 2 else f"sensor.entity_{index}",
        )
        for index in range(32)
    )

    monkeypatch.setattr(entities, "ENTITY_DEFINITIONS", definitions)

    with pytest.raises(ValueError, match="Duplicate entity IDs"):
        validate_entity_definitions()


def test_validate_duplicate_entity_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definitions = tuple(
        SimpleNamespace(
            key="duplicate" if index < 2 else f"key_{index}",
            unique_id=f"unique_{index}",
            entity_id=f"sensor.entity_{index}",
        )
        for index in range(32)
    )

    monkeypatch.setattr(entities, "ENTITY_DEFINITIONS", definitions)

    with pytest.raises(ValueError, match="Duplicate entity keys"):
        validate_entity_definitions()


def test_validate_general_measurement_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(entities, "GENERAL_MEASUREMENTS", ())

    with pytest.raises(ValueError, match="Expected 13 general"):
        validate_entity_definitions()


def test_validate_segment_measurement_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(entities, "SEGMENT_MEASUREMENTS", ())

    with pytest.raises(ValueError, match="Expected 15 segment"):
        validate_entity_definitions()


def test_validate_diagnostic_entity_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(entities, "DIAGNOSTIC_ENTITIES", ())

    with pytest.raises(ValueError, match="Expected 4 diagnostic"):
        validate_entity_definitions()
