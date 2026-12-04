"""Parse and normalize measurement data from the Withings Health Data API."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SOURCE_FILE = PROJECT_ROOT / ".withings_measurements.json"
OUTPUT_FILE = PROJECT_ROOT / ".withings_measurements_normalized.json"


# Withings measurement type: (description, display unit)
MEASUREMENT_DEFINITIONS: dict[int, tuple[str, str]] = {
    1: ("Weight", "kg"),
    4: ("Height", "m"),
    5: ("Fat-free mass", "kg"),
    6: ("Body fat percentage", "%"),
    8: ("Fat mass", "kg"),
    76: ("Muscle mass", "kg"),
    77: ("Hydration", "kg"),
    88: ("Bone mass", "kg"),
    168: ("Extracellular water", "kg"),
    169: ("Intracellular water", "kg"),
    170: ("Visceral fat", "index"),
    173: ("Segmental fat-free mass", "kg"),
    174: ("Segmental fat mass", "kg"),
    175: ("Segmental muscle mass", "kg"),
    226: ("Basal metabolic rate", "kcal/day"),
    227: ("Metabolic age", "years"),
}


# Withings body position codes.
POSITION_DEFINITIONS: dict[int, str] = {
    2: "right_arm",
    3: "left_arm",
    10: "left_leg",
    11: "right_leg",
    12: "torso",
}


SEGMENT_MEASUREMENT_TYPES = {173, 174, 175}


@dataclass(frozen=True)
class Measurement:
    """One normalized Withings measurement."""

    type: int
    name: str
    value: float
    unit: str
    raw_value: int | float
    raw_unit: int
    position: int | None = None
    position_name: str | None = None
    algo: int | None = None
    fm: int | None = None


@dataclass(frozen=True)
class MeasurementGroup:
    """All measurements belonging to one Withings measurement group."""

    date: int
    datetime_utc: str
    category: int | None
    deviceid: str | None
    grpid: int | None
    measurements: list[Measurement]


def _require_dict(value: object, description: str) -> dict[str, Any]:
    """Validate that a value is a dictionary."""
    if not isinstance(value, dict):
        raise RuntimeError(f"Invalid {description}: expected an object.")

    return value


def _require_int(value: object, description: str) -> int:
    """Validate an integer without accepting booleans."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise RuntimeError(f"Invalid {description}: expected an integer.")

    return value


def _require_number(value: object, description: str) -> int | float:
    """Validate a finite numeric value without accepting booleans."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise RuntimeError(f"Invalid {description}: expected a number.")

    if not math.isfinite(float(value)):
        raise RuntimeError(f"Invalid {description}: value must be finite.")

    return value


def _optional_int(value: object) -> int | None:
    """Return an optional integer."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value

    return None


def normalize_measurement(data: object) -> Measurement:
    """Convert one raw Withings measurement into a normalized measurement."""
    raw = _require_dict(data, "measurement")

    measure_type = _require_int(raw.get("type"), "measurement type")
    raw_value = _require_number(raw.get("value"), "measurement value")
    raw_unit = _require_int(raw.get("unit"), "measurement unit")

    definition = MEASUREMENT_DEFINITIONS.get(
        measure_type,
        (f"Unknown measurement type {measure_type}", "unknown"),
    )

    name, display_unit = definition

    # Withings stores values using a decimal exponent in the unit field.
    normalized_value = float(raw_value) * (10.0**raw_unit)

    if not math.isfinite(normalized_value):
        raise RuntimeError("Normalized measurement value is not finite.")

    position: int | None = None
    position_name: str | None = None

    if measure_type in SEGMENT_MEASUREMENT_TYPES:
        position_value = raw.get("position")

        if position_value is not None:
            position = _require_int(
                position_value,
                "segment position",
            )
            position_name = POSITION_DEFINITIONS.get(
                position,
                f"unknown_position_{position}",
            )

    return Measurement(
        type=measure_type,
        name=name,
        value=normalized_value,
        unit=display_unit,
        raw_value=raw_value,
        raw_unit=raw_unit,
        position=position,
        position_name=position_name,
        algo=_optional_int(raw.get("algo")),
        fm=_optional_int(raw.get("fm")),
    )


def parse_measurement_group(data: object) -> MeasurementGroup:
    """Parse one complete Withings measurement group."""
    group = _require_dict(data, "measurement group")

    timestamp = _require_int(group.get("date"), "measurement date")

    measurements_data = group.get("measures")

    if not isinstance(measurements_data, list):
        raise RuntimeError("Invalid measures: expected a list.")

    measurements = [normalize_measurement(measurement) for measurement in measurements_data]

    datetime_utc = datetime.fromtimestamp(
        timestamp,
        tz=UTC,
    ).isoformat()

    return MeasurementGroup(
        date=timestamp,
        datetime_utc=datetime_utc,
        category=_optional_int(group.get("category")),
        deviceid=(group.get("deviceid") if isinstance(group.get("deviceid"), str) else None),
        grpid=_optional_int(group.get("grpid")),
        measurements=measurements,
    )


def parse_response(response: object) -> list[MeasurementGroup]:
    """Parse a complete Withings API response."""
    result = _require_dict(response, "API response")

    status = result.get("status")

    if status != 0:
        raise RuntimeError(f"Cannot parse Withings response: API status is {status}.")

    body = _require_dict(result.get("body"), "API response body")
    groups_data = body.get("measuregrps")

    if not isinstance(groups_data, list):
        raise RuntimeError("Invalid measuregrps: expected a list.")

    return [parse_measurement_group(group) for group in groups_data]
