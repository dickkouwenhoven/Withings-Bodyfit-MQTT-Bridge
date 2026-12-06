import pytest

from withings_bridge.measurement_manager import (
    normalize_measurement,
    parse_measurement_group,
    parse_response,
)
from withings_bridge import measurement_manager
from withings_bridge.paths import DATA_DIR


def test_normalize_weight() -> None:
    measurement = normalize_measurement({"type": 1, "value": 75600, "unit": -3})

    assert measurement.name == "Weight"
    assert measurement.value == pytest.approx(75.6)
    assert measurement.unit == "kg"
    assert measurement.raw_value == 75600
    assert measurement.raw_unit == -3


def test_normalize_unknown_measurement_type() -> None:
    measurement = normalize_measurement({"type": 999, "value": 123, "unit": -1})

    assert measurement.name == "Unknown measurement type 999"
    assert measurement.value == pytest.approx(12.3)
    assert measurement.unit == "unknown"


def test_normalize_segment_measurement() -> None:
    measurement = normalize_measurement(
        {
            "type": 173,
            "value": 12500,
            "unit": -3,
            "position": 2,
        }
    )

    assert measurement.name == "Segmental fat-free mass"
    assert measurement.value == pytest.approx(12.5)
    assert measurement.position == 2
    assert measurement.position_name == "right_arm"


def test_normalize_unknown_segment_position() -> None:
    measurement = normalize_measurement(
        {
            "type": 173,
            "value": 12500,
            "unit": -3,
            "position": 99,
        }
    )

    assert measurement.position == 99
    assert measurement.position_name == "unknown_position_99"


def test_segment_positions_remain_separate() -> None:
    right_arm = normalize_measurement({"type": 173, "value": 12500, "unit": -3, "position": 2})
    left_arm = normalize_measurement({"type": 173, "value": 13000, "unit": -3, "position": 3})

    assert right_arm.value == pytest.approx(12.5)
    assert left_arm.value == pytest.approx(13.0)
    assert right_arm.position != left_arm.position


def test_parse_measurement_group() -> None:
    group = parse_measurement_group(
        {
            "date": 1700000000,
            "category": 1,
            "deviceid": "test-device",
            "grpid": 12345,
            "measures": [
                {"type": 1, "value": 75600, "unit": -3},
            ],
        }
    )

    assert group.date == 1700000000
    assert group.datetime_utc == "2023-11-14T22:13:20+00:00"
    assert group.category == 1
    assert group.deviceid == "test-device"
    assert group.grpid == 12345
    assert len(group.measurements) == 1
    assert group.measurements[0].value == pytest.approx(75.6)


def test_parse_response() -> None:
    response = {
        "status": 0,
        "body": {
            "measuregrps": [
                {
                    "date": 1700000000,
                    "measures": [
                        {"type": 1, "value": 75600, "unit": -3},
                    ],
                },
                {
                    "date": 1700000100,
                    "measures": [
                        {"type": 6, "value": 235, "unit": -1},
                    ],
                },
            ]
        },
    }

    groups = parse_response(response)

    assert len(groups) == 2
    assert groups[0].measurements[0].value == pytest.approx(75.6)
    assert groups[1].measurements[0].value == pytest.approx(23.5)


def test_parse_response_rejects_nonzero_status() -> None:
    with pytest.raises(RuntimeError, match="API status"):
        parse_response({"status": 1, "body": {"measuregrps": []}})


def test_parse_response_rejects_invalid_groups() -> None:
    with pytest.raises(RuntimeError, match="measuregrps"):
        parse_response({"status": 0, "body": {"measuregrps": None}})


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({"type": True, "value": 100, "unit": 0}, "measurement type"),
        ({"type": 1, "value": True, "unit": 0}, "measurement value"),
        ({"type": 1, "value": 100, "unit": False}, "measurement unit"),
        ({"type": 1, "value": float("nan"), "unit": 0}, "finite"),
        ({"type": 1, "value": float("inf"), "unit": 0}, "finite"),
    ],
)
def test_normalize_measurement_rejects_invalid_values(
    data: dict[str, object],
    error: str,
) -> None:
    with pytest.raises(RuntimeError, match=error):
        normalize_measurement(data)


def test_parse_measurement_group_rejects_invalid_measures() -> None:
    with pytest.raises(RuntimeError, match="measures"):
        parse_measurement_group({"date": 1700000000, "measures": None})


def test_parse_measurement_group_with_invalid_optional_fields() -> None:
    group = parse_measurement_group(
        {
            "date": 1700000000,
            "category": True,
            "deviceid": 12345,
            "grpid": False,
            "measures": [],
        }
    )

    assert group.category is None
    assert group.deviceid is None
    assert group.grpid is None
    assert group.measurements == []


def test_normalize_measurement_rejects_non_dict() -> None:
    with pytest.raises(RuntimeError, match="Invalid measurement: expected an object"):
        normalize_measurement("invalid")


def test_normalize_segment_measurement_without_position() -> None:
    measurement = normalize_measurement(
        {
            "type": 173,
            "value": 500,
            "unit": 0,
        }
    )

    assert measurement.position is None
    assert measurement.position_name is None


def test_normalize_measurement_rejects_non_finite_normalized_value() -> None:
    with pytest.raises(
        RuntimeError,
        match="Normalized measurement value is not finite",
    ):
        normalize_measurement(
            {
                "type": 1,
                "value": 1e308,
                "unit": 308,
            }
        )


def test_measurement_files_use_data_dir() -> None:
    assert measurement_manager.SOURCE_FILE == (
        DATA_DIR / ".withings_measurements.json"
    )
    assert measurement_manager.OUTPUT_FILE == (
        DATA_DIR / ".withings_measurements_normalized.json"
    )
