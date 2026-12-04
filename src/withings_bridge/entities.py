"""Home Assistant entity definitions for the Withings integration."""

from dataclasses import dataclass

INTEGRATION_ID = "withings"
DEVICE_NAME = "Withings Body Fit"
MANUFACTURER = "Withings"
MODEL = "Body Fit"


@dataclass(frozen=True, slots=True)
class EntityDefinition:
    """Definition of one Home Assistant entity."""

    key: str
    name: str
    domain: str = "sensor"
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None
    icon: str | None = None
    measurement_type: int | None = None
    position_code: int | None = None
    position: str | None = None

    @property
    def unique_id(self) -> str:
        """Return the stable Home Assistant unique ID."""
        return f"{INTEGRATION_ID}_{self.key}"

    @property
    def entity_id(self) -> str:
        """Return the suggested Home Assistant entity ID."""
        return f"{self.domain}.{INTEGRATION_ID}_{self.key}"


# ---------------------------------------------------------------------------
# General measurements
# ---------------------------------------------------------------------------

GENERAL_MEASUREMENTS: tuple[EntityDefinition, ...] = (
    EntityDefinition(
        key="weight",
        name="Weight",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:weight-kilogram",
        measurement_type=1,
    ),
    EntityDefinition(
        key="height",
        name="Height",
        unit="m",
        device_class="distance",
        state_class="measurement",
        icon="mdi:human-male-height",
        measurement_type=4,
    ),
    EntityDefinition(
        key="fat_free_mass",
        name="Fat-free mass",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:weight",
        measurement_type=5,
    ),
    EntityDefinition(
        key="body_fat_percentage",
        name="Body fat percentage",
        unit="%",
        state_class="measurement",
        icon="mdi:percent",
        measurement_type=6,
    ),
    EntityDefinition(
        key="fat_mass",
        name="Fat mass",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:weight",
        measurement_type=8,
    ),
    EntityDefinition(
        key="muscle_mass",
        name="Muscle mass",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:arm-flex",
        measurement_type=76,
    ),
    EntityDefinition(
        key="hydration",
        name="Hydration",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:water-percent",
        measurement_type=77,
    ),
    EntityDefinition(
        key="bone_mass",
        name="Bone mass",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:bone",
        measurement_type=88,
    ),
    EntityDefinition(
        key="extracellular_water",
        name="Extracellular water",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:water",
        measurement_type=168,
    ),
    EntityDefinition(
        key="intracellular_water",
        name="Intracellular water",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon="mdi:water",
        measurement_type=169,
    ),
    EntityDefinition(
        key="visceral_fat",
        name="Visceral fat",
        state_class="measurement",
        icon="mdi:chart-donut",
        measurement_type=170,
    ),
    EntityDefinition(
        key="basal_metabolic_rate",
        name="Basal metabolic rate",
        unit="kcal/d",
        state_class="measurement",
        icon="mdi:fire",
        measurement_type=226,
    ),
    EntityDefinition(
        key="metabolic_age",
        name="Metabolic age",
        unit="y",
        state_class="measurement",
        icon="mdi:calendar-account",
        measurement_type=227,
    ),
)


# ---------------------------------------------------------------------------
# Segment measurements
# ---------------------------------------------------------------------------

POSITIONS: tuple[tuple[int, str, str], ...] = (
    (2, "right_arm", "Right arm"),
    (3, "left_arm", "Left arm"),
    (10, "left_leg", "Left leg"),
    (11, "right_leg", "Right leg"),
    (12, "torso", "Torso"),
)


SEGMENT_MEASUREMENT_TYPES: tuple[tuple[int, str, str, str], ...] = (
    (173, "segmental_fat_free_mass", "Segmental fat-free mass", "mdi:weight"),
    (174, "segmental_fat_mass", "Segmental fat mass", "mdi:weight"),
    (175, "segmental_muscle_mass", "Segmental muscle mass", "mdi:arm-flex"),
)


SEGMENT_MEASUREMENTS: tuple[EntityDefinition, ...] = tuple(
    EntityDefinition(
        key=f"{measurement_key}_{position_key}",
        name=f"{measurement_name} - {position_name}",
        unit="kg",
        device_class="weight",
        state_class="measurement",
        icon=icon,
        measurement_type=measurement_type,
        position_code=position_code,
        position=position_key,
    )
    for measurement_type, measurement_key, measurement_name, icon in SEGMENT_MEASUREMENT_TYPES
    for position_code, position_key, position_name in POSITIONS
)


# ---------------------------------------------------------------------------
# Diagnostic entities
# ---------------------------------------------------------------------------

DIAGNOSTIC_ENTITIES: tuple[EntityDefinition, ...] = (
    EntityDefinition(
        key="last_measurement",
        name="Last measurement",
        device_class="timestamp",
        entity_category="diagnostic",
        icon="mdi:scale",
    ),
    EntityDefinition(
        key="last_synchronization",
        name="Last synchronization",
        device_class="timestamp",
        entity_category="diagnostic",
        icon="mdi:sync",
    ),
    EntityDefinition(
        key="api_status",
        name="API status",
        domain="binary_sensor",
        device_class="connectivity",
        entity_category="diagnostic",
        icon="mdi:cloud-check",
    ),
    EntityDefinition(
        key="measurement_count",
        name="Measurement count",
        state_class="measurement",
        entity_category="diagnostic",
        icon="mdi:counter",
    ),
)


# ---------------------------------------------------------------------------
# Complete entity collection
# ---------------------------------------------------------------------------

ENTITY_DEFINITIONS: tuple[EntityDefinition, ...] = (
    GENERAL_MEASUREMENTS + SEGMENT_MEASUREMENTS + DIAGNOSTIC_ENTITIES
)


def validate_entity_definitions() -> None:
    """Validate entity count and uniqueness of IDs."""
    expected_count = 32

    if len(ENTITY_DEFINITIONS) != expected_count:
        raise ValueError(f"Expected {expected_count} entities, found {len(ENTITY_DEFINITIONS)}.")

    unique_ids = [entity.unique_id for entity in ENTITY_DEFINITIONS]

    if len(unique_ids) != len(set(unique_ids)):
        raise ValueError("Duplicate entity unique IDs found.")

    entity_ids = [entity.entity_id for entity in ENTITY_DEFINITIONS]

    if len(entity_ids) != len(set(entity_ids)):
        raise ValueError("Duplicate entity IDs found.")

    keys = [entity.key for entity in ENTITY_DEFINITIONS]

    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate entity keys found.")

    if len(GENERAL_MEASUREMENTS) != 13:
        raise ValueError("Expected 13 general measurement entities.")

    if len(SEGMENT_MEASUREMENTS) != 15:
        raise ValueError("Expected 15 segment measurement entities.")

    if len(DIAGNOSTIC_ENTITIES) != 4:
        raise ValueError("Expected 4 diagnostic entities.")
