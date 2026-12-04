"""Application entry point for the Withings MQTT bridge."""

from __future__ import annotations

import asyncio
import logging

from ha_mqtt_sdk.core.async_sdk import AsyncHASDK

from .config import load_settings
from .entities import INTEGRATION_ID
from .withings_plugin import WithingsPlugin

LOGGER = logging.getLogger(__name__)


async def run() -> None:
    """Start and run the Withings MQTT bridge."""

    settings = load_settings()

    logging.basicConfig(
        level=getattr(logging, settings.bridge.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    sdk = AsyncHASDK(mqtt_settings=settings.mqtt)
    plugin = WithingsPlugin(settings)

    sdk.use_plugin(INTEGRATION_ID, plugin)

    LOGGER.info("Starting Withings MQTT bridge.")

    try:
        await sdk.run()

        LOGGER.info("Withings MQTT bridge started.")

        await asyncio.Event().wait()

    finally:
        LOGGER.info("Stopping Withings MQTT bridge.")
        await sdk.shutdown()


def main() -> None:
    """Run the application."""

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        LOGGER.info("Application interrupted by user.")


if __name__ == "__main__":
    main()
