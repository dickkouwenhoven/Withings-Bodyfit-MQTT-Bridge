"""Home Assistant plugin for the Withings integration."""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from aiohttp import ClientError
from ha_mqtt_sdk import HADomain
from ha_mqtt_sdk.core.async_plugin_interface import AsyncIntegrationPlugin
from ha_mqtt_sdk.core.async_sdk import AsyncHASDK
from ha_mqtt_sdk.models.device_info import DeviceInfo

from .config import Settings
from .entities import (
    DEVICE_NAME,
    ENTITY_DEFINITIONS,
    INTEGRATION_ID,
    MANUFACTURER,
    MODEL,
    EntityDefinition,
    validate_entity_definitions,
)
from .measurement_manager import MeasurementGroup, parse_response
from .withings_client import get_measurements

LOGGER = logging.getLogger(__name__)


class WithingsPlugin(AsyncIntegrationPlugin):
    """Manage Withings measurements and Home Assistant entities."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._sdk: AsyncHASDK | None = None
        self._task: asyncio.Task[None] | None = None
        self._entities: dict[str, Any] = {}
        self._online: bool | None = None

        self._device_info: DeviceInfo = {
            "identifiers": [(INTEGRATION_ID, INTEGRATION_ID)],
            "manufacturer": MANUFACTURER,
            "model": MODEL,
            "name": DEVICE_NAME,
        }

    async def setup(self, sdk: AsyncHASDK) -> None:
        """Create and register all Home Assistant entities."""
        validate_entity_definitions()
        self._sdk = sdk

        for definition in ENTITY_DEFINITIONS:
            entity = self._create_entity(definition)
            await sdk.register(entity)
            self._entities[definition.key] = entity

        LOGGER.info(
            "Registered %d Withings Home Assistant entities.",
            len(self._entities),
        )

    def _create_entity(self, definition: EntityDefinition) -> Any:
        """Create one Home Assistant entity from its definition."""
        if definition.domain == "sensor":
            domain = HADomain.SENSOR
        elif definition.domain == "binary_sensor":
            domain = HADomain.BINARY_SENSOR
        else:
            raise ValueError(f"Unsupported entity domain: {definition.domain}")

        extra: dict[str, Any] = {}

        if definition.unit is not None:
            extra["unit_of_measurement"] = definition.unit

        if definition.device_class is not None:
            extra["device_class"] = definition.device_class

        if definition.state_class is not None:
            extra["state_class"] = definition.state_class

        if definition.entity_category is not None:
            extra["entity_category"] = definition.entity_category

        if definition.icon is not None:
            extra["icon"] = definition.icon

        return self._require_sdk().create_entity(
            domain=domain,
            name=definition.name,
            unique_id=definition.unique_id,
            device_info=self._device_info,
            extra=extra,
        )

    async def start(self) -> None:
        """Start periodic measurement synchronization."""
        if self._task is not None and not self._task.done():
            return

        LOGGER.info("Starting Withings synchronization.")

        self._task = asyncio.create_task(
            self._synchronization_loop(),
            name="withings-synchronization",
        )

    async def stop(self) -> None:
        """Stop synchronization and clean up."""
        LOGGER.info("Stopping Withings synchronization.")

        if self._task is not None:
            self._task.cancel()

            try:
                await self._task
            except asyncio.CancelledError:
                pass
            finally:
                self._task = None

        if self._online is not False:
            await self._publish_api_status(False)
            await self._set_availability(False)

    async def handle_command(
        self,
        topic: str,
        payload: str,
    ) -> None:
        """Withings entities are read-only."""
        LOGGER.warning(
            "Ignoring unsupported command: topic=%s payload=%s",
            topic,
            payload,
        )

    async def _synchronization_loop(self) -> None:
        """Retrieve and publish measurements periodically."""
        interval = self._settings.bridge.sync_interval_seconds

        while True:
            try:
                await self._synchronize()

            except asyncio.CancelledError:
                raise

            except (TimeoutError, ClientError, RuntimeError):
                LOGGER.exception("Withings synchronization failed.")

                try:
                    await self._publish_api_status(False)
                except (TimeoutError, ClientError, RuntimeError):
                    LOGGER.exception("Could not publish Withings API offline status.")

                try:
                    await self._set_availability(False)
                except (TimeoutError, ClientError, RuntimeError):
                    LOGGER.exception("Could not publish entity offline availability.")

            await asyncio.sleep(interval)

    async def _synchronize(self) -> None:
        """Retrieve, normalize and publish Withings measurements."""
        LOGGER.info("Retrieving Withings measurements.")

        response = await get_measurements()
        groups = parse_response(response)

        if not groups:
            LOGGER.warning("No Withings measurement groups received.")

        # The Withings API request and response parsing succeeded.
        await self._publish_api_status(True)

        await self._publish_measurements(groups)

        LOGGER.info(
            "Withings synchronization completed: %d groups, %d measurements.",
            len(groups),
            sum(len(group.measurements) for group in groups),
        )

    async def _publish_measurements(
        self,
        groups: list[MeasurementGroup],
    ) -> None:
        """Publish the latest available value for each measurement."""
        sdk = self._require_sdk()

        latest_values: dict[tuple[int, int | None], float] = {}

        for group in sorted(groups, key=lambda item: item.date):
            for measurement in group.measurements:
                key = (measurement.type, measurement.position)
                latest_values[key] = measurement.value

        for definition in ENTITY_DEFINITIONS:
            if definition.key in {
                "api_status",
                "last_measurement",
                "last_synchronization",
                "measurement_count",
            }:
                continue

            if definition.measurement_type is None:
                continue

            key = (
                definition.measurement_type,
                definition.position_code,
            )

            value = latest_values.get(key)

            if value is not None:
                await sdk.update_state(
                    self._entities[definition.key],
                    value,
                    qos=self._settings.mqtt_qos,
                    retain=True,
                )

        if groups:
            latest_group = max(groups, key=lambda item: item.date)

            await sdk.update_state(
                self._entities["last_measurement"],
                latest_group.datetime_utc,
                qos=self._settings.mqtt_qos,
                retain=True,
            )

        await sdk.update_state(
            self._entities["last_synchronization"],
            datetime.now(UTC).isoformat(),
            qos=self._settings.mqtt_qos,
            retain=True,
        )

        measurement_count = sum(len(group.measurements) for group in groups)

        await sdk.update_state(
            self._entities["measurement_count"],
            measurement_count,
            qos=self._settings.mqtt_qos,
            retain=True,
        )

        await self._set_availability(True)

    async def _publish_api_status(self, online: bool) -> None:
        """Publish the Withings API connectivity state."""
        sdk = self._require_sdk()
        state = "ON" if online else "OFF"

        await sdk.update_state(
            self._entities["api_status"], state, qos=self._settings.mqtt_qos, retain=True
        )

    async def _set_availability(self, online: bool) -> None:
        """Publish availability only when the status changes."""
        if self._online is online:
            return

        sdk = self._require_sdk()

        for key, entity in self._entities.items():
            if key == "api_status":
                continue

            await sdk.update_availability(
                entity,
                online,
                qos=self._settings.mqtt_qos,
            )

        self._online = online

        LOGGER.info(
            "Withings entity availability changed: %s",
            "online" if online else "offline",
        )

    def _require_sdk(self) -> AsyncHASDK:
        """Return the initialized SDK."""
        if self._sdk is None:
            raise RuntimeError("Withings plugin has not been initialized.")

        return self._sdk
