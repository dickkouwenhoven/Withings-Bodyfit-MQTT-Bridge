import asyncio
import logging
import runpy
import sys
from collections.abc import Coroutine
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from withings_bridge import __main__ as app
from withings_bridge.entities import INTEGRATION_ID


@pytest.fixture
def settings() -> SimpleNamespace:
    return SimpleNamespace(
        mqtt=MagicMock(name="mqtt_settings"),
        bridge=SimpleNamespace(log_level="INFO"),
    )


@pytest.fixture
def sdk() -> MagicMock:
    instance = MagicMock()
    instance.run = AsyncMock()
    instance.shutdown = AsyncMock()
    instance.use_plugin = MagicMock()
    return instance


@pytest.mark.asyncio
async def test_run_initializes_sdk_and_plugin(
    monkeypatch: pytest.MonkeyPatch,
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> None:
    plugin = MagicMock()
    sdk_factory = MagicMock(return_value=sdk)
    plugin_factory = MagicMock(return_value=plugin)

    monkeypatch.setattr(app, "load_settings", lambda: settings)
    monkeypatch.setattr(
        "withings_bridge.__main__.AsyncHASDK",
        sdk_factory,
    )
    monkeypatch.setattr(
        "withings_bridge.__main__.WithingsPlugin",
        plugin_factory,
    )

    async def stop_after_start() -> None:
        raise asyncio.CancelledError

    event = MagicMock()
    event.wait = AsyncMock(side_effect=stop_after_start)
    monkeypatch.setattr(asyncio, "Event", MagicMock(return_value=event))

    with pytest.raises(asyncio.CancelledError):
        await app.run()

    sdk_factory.assert_called_once_with(mqtt_settings=settings.mqtt)
    plugin_factory.assert_called_once_with(settings)
    sdk.use_plugin.assert_called_once_with(INTEGRATION_ID, plugin)
    sdk.run.assert_awaited_once()
    sdk.shutdown.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_shuts_down_sdk_when_startup_fails(
    monkeypatch: pytest.MonkeyPatch,
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> None:
    monkeypatch.setattr(app, "load_settings", lambda: settings)
    monkeypatch.setattr(
        "withings_bridge.__main__.AsyncHASDK",
        MagicMock(return_value=sdk),
    )
    monkeypatch.setattr(
        "withings_bridge.__main__.WithingsPlugin",
        MagicMock(),
    )

    sdk.run.side_effect = RuntimeError("MQTT connection failed")

    with pytest.raises(RuntimeError, match="MQTT connection failed"):
        await app.run()

    sdk.shutdown.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_shuts_down_sdk_when_wait_is_cancelled(
    monkeypatch: pytest.MonkeyPatch,
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> None:
    monkeypatch.setattr(app, "load_settings", lambda: settings)
    monkeypatch.setattr(
        "withings_bridge.__main__.AsyncHASDK",
        MagicMock(return_value=sdk),
    )
    monkeypatch.setattr(
        "withings_bridge.__main__.WithingsPlugin",
        MagicMock(),
    )

    event = MagicMock()
    event.wait = AsyncMock(side_effect=asyncio.CancelledError)
    monkeypatch.setattr(asyncio, "Event", MagicMock(return_value=event))

    with pytest.raises(asyncio.CancelledError):
        await app.run()

    sdk.run.assert_awaited_once()
    sdk.shutdown.assert_awaited_once()


def test_main_starts_application(monkeypatch: pytest.MonkeyPatch) -> None:
    run = MagicMock()
    asyncio_run = MagicMock()

    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(asyncio, "run", asyncio_run)

    app.main()

    run.assert_called_once_with()
    asyncio_run.assert_called_once()
    assert asyncio_run.call_args.args[0] is run.return_value


@pytest.mark.asyncio
async def test_run_configures_logging(
    monkeypatch: pytest.MonkeyPatch,
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> None:
    settings.bridge.log_level = "DEBUG"

    monkeypatch.setattr(app, "load_settings", lambda: settings)
    monkeypatch.setattr(
        "withings_bridge.__main__.AsyncHASDK",
        MagicMock(return_value=sdk),
    )
    monkeypatch.setattr(
        "withings_bridge.__main__.WithingsPlugin",
        MagicMock(),
    )

    event = MagicMock()
    event.wait = AsyncMock(side_effect=asyncio.CancelledError)
    monkeypatch.setattr(asyncio, "Event", MagicMock(return_value=event))

    basic_config = MagicMock()
    monkeypatch.setattr(logging, "basicConfig", basic_config)

    with pytest.raises(asyncio.CancelledError):
        await app.run()

    basic_config.assert_called_once_with(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def test_main_handles_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def interrupt(
        coroutine: Coroutine[Any, Any, None],
    ) -> None:
        coroutine.close()
        raise KeyboardInterrupt

    asyncio_run = MagicMock(side_effect=interrupt)
    monkeypatch.setattr(asyncio, "run", asyncio_run)

    app.main()

    asyncio_run.assert_called_once()


def test_module_entrypoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def close_coroutine(
        coroutine: Coroutine[Any, Any, None],
    ) -> None:
        coroutine.close()

    asyncio_run = MagicMock(side_effect=close_coroutine)

    monkeypatch.setattr(asyncio, "run", asyncio_run)
    monkeypatch.delitem(sys.modules, "withings_bridge.__main__")

    runpy.run_module(
        "withings_bridge.__main__",
        run_name="__main__",
    )

    asyncio_run.assert_called_once()
