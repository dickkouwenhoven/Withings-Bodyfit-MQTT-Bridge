import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientError

import withings_bridge.withings_plugin as withings_plugin
from withings_bridge.config import Settings
from withings_bridge.entities import ENTITY_DEFINITIONS, EntityDefinition
from withings_bridge.measurement_manager import MeasurementGroup
from withings_bridge.withings_plugin import WithingsPlugin


@pytest.fixture
def settings() -> SimpleNamespace:
    return SimpleNamespace(
        mqtt_qos=1,
        bridge=SimpleNamespace(sync_interval_seconds=900),
    )


@pytest.fixture
def sdk() -> MagicMock:
    mock_sdk = MagicMock()
    mock_sdk.create_entity.side_effect = lambda **kwargs: object()
    mock_sdk.register = AsyncMock()
    mock_sdk.update_state = AsyncMock()
    mock_sdk.update_availability = AsyncMock()
    return mock_sdk


@pytest.fixture
async def plugin(
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> WithingsPlugin:
    instance = WithingsPlugin(cast(Settings, settings))
    await instance.setup(sdk)
    return instance


def make_group(
    date: datetime,
    measurements: list[SimpleNamespace],
) -> SimpleNamespace:
    return SimpleNamespace(
        date=date,
        datetime_utc=date.isoformat(),
        measurements=measurements,
    )


def make_measurement(
    measurement_type: int,
    value: float,
    position: int | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        type=measurement_type,
        value=value,
        position=position,
    )


@pytest.mark.asyncio
async def test_setup_registers_all_entities(
    settings: SimpleNamespace,
    sdk: MagicMock,
) -> None:
    plugin = WithingsPlugin(cast(Settings, settings))

    await plugin.setup(sdk)

    assert len(plugin._entities) == len(ENTITY_DEFINITIONS)
    assert sdk.register.await_count == len(ENTITY_DEFINITIONS)
    assert sdk.create_entity.call_count == len(ENTITY_DEFINITIONS)


@pytest.mark.asyncio
async def test_setup_validates_entity_definitions(
    settings: SimpleNamespace,
    sdk: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate = MagicMock()

    monkeypatch.setattr(
        withings_plugin,
        "validate_entity_definitions",
        validate,
    )

    plugin = WithingsPlugin(cast(Settings, settings))
    await plugin.setup(sdk)

    validate.assert_called_once_with()


@pytest.mark.asyncio
async def test_setup_rejects_unsupported_entity_domain(
    settings: SimpleNamespace,
    sdk: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definition = SimpleNamespace(
        domain="unsupported",
        name="Test",
        unique_id="test",
        unit=None,
        device_class=None,
        state_class=None,
        entity_category=None,
        icon=None,
    )

    plugin = WithingsPlugin(cast(Settings, settings))
    plugin._sdk = sdk

    with pytest.raises(ValueError, match="Unsupported entity domain"):
        plugin._create_entity(cast(EntityDefinition, definition))


@pytest.mark.asyncio
async def test_require_sdk_without_setup(
    settings: SimpleNamespace,
) -> None:
    plugin = WithingsPlugin(cast(Settings, settings))

    with pytest.raises(
        RuntimeError,
        match="has not been initialized",
    ):
        plugin._require_sdk()


@pytest.mark.asyncio
async def test_publish_api_status_online(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    await plugin._publish_api_status(True)

    api_entity = plugin._entities["api_status"]

    sdk.update_state.assert_awaited_once_with(
        api_entity,
        "ON",
        qos=1,
        retain=True,
    )


@pytest.mark.asyncio
async def test_publish_api_status_offline(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    await plugin._publish_api_status(False)

    api_entity = plugin._entities["api_status"]

    sdk.update_state.assert_awaited_once_with(
        api_entity,
        "OFF",
        qos=1,
        retain=True,
    )


@pytest.mark.asyncio
async def test_set_availability_updates_entities_except_api_status(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    await plugin._set_availability(True)

    assert sdk.update_availability.await_count == (len(plugin._entities) - 1)

    updated_entities = {call.args[0] for call in sdk.update_availability.await_args_list}

    assert plugin._entities["api_status"] not in updated_entities
    assert plugin._online is True

    for call in sdk.update_availability.await_args_list:
        assert call.args[1] is True
        assert call.kwargs["qos"] == 1


@pytest.mark.asyncio
async def test_set_availability_skips_unchanged_status(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    await plugin._set_availability(True)

    first_call_count = sdk.update_availability.await_count

    await plugin._set_availability(True)

    assert sdk.update_availability.await_count == first_call_count


@pytest.mark.asyncio
async def test_publish_measurements(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    now = datetime.now(UTC)

    groups = [
        make_group(
            now - timedelta(days=1),
            [make_measurement(1, 74.0)],
        ),
        make_group(
            now,
            [
                make_measurement(1, 75.0),
                make_measurement(6, 18.5),
            ],
        ),
    ]

    await plugin._publish_measurements(cast(list[MeasurementGroup], groups))

    calls = sdk.update_state.await_args_list

    weight_definition = next(
        definition
        for definition in ENTITY_DEFINITIONS
        if definition.measurement_type == 1 and definition.position_code is None
    )

    weight_calls = [
        call for call in calls if call.args[0] == plugin._entities[weight_definition.key]
    ]

    assert len(weight_calls) == 1
    assert weight_calls[0].args[1] == 75.0

    assert plugin._online is True
    assert sdk.update_availability.await_count == (len(plugin._entities) - 1)


@pytest.mark.asyncio
async def test_publish_measurements_keeps_segment_values_separate(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    now = datetime.now(UTC)

    groups = [
        make_group(
            now,
            [
                make_measurement(173, 8.1, 2),
                make_measurement(173, 8.2, 3),
                make_measurement(173, 9.5, 10),
                make_measurement(173, 9.6, 11),
                make_measurement(173, 20.0, 12),
            ],
        )
    ]

    await plugin._publish_measurements(cast(list[MeasurementGroup], groups))

    for position, expected_value in [
        (2, 8.1),
        (3, 8.2),
        (10, 9.5),
        (11, 9.6),
        (12, 20.0),
    ]:
        definition = next(
            item
            for item in ENTITY_DEFINITIONS
            if item.measurement_type == 173 and item.position_code == position
        )

        matching_calls = [
            call
            for call in sdk.update_state.await_args_list
            if call.args[0] == plugin._entities[definition.key]
        ]

        assert len(matching_calls) == 1
        assert matching_calls[0].args[1] == expected_value


@pytest.mark.asyncio
async def test_synchronize_success(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    groups = [
        make_group(
            datetime.now(UTC),
            [make_measurement(1, 75.0)],
        )
    ]

    get_measurements = AsyncMock(return_value={"status": 0})
    parse_response = MagicMock(return_value=groups)
    publish_api_status = AsyncMock()
    publish_measurements = AsyncMock()

    monkeypatch.setattr(
        withings_plugin,
        "get_measurements",
        get_measurements,
    )
    monkeypatch.setattr(
        withings_plugin,
        "parse_response",
        parse_response,
    )
    monkeypatch.setattr(
        plugin,
        "_publish_api_status",
        publish_api_status,
    )
    monkeypatch.setattr(
        plugin,
        "_publish_measurements",
        publish_measurements,
    )

    await plugin._synchronize()

    get_measurements.assert_awaited_once_with()
    parse_response.assert_called_once_with({"status": 0})
    publish_api_status.assert_awaited_once_with(True)
    publish_measurements.assert_awaited_once_with(groups)


@pytest.mark.asyncio
async def test_synchronize_without_measurement_groups(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_plugin,
        "get_measurements",
        AsyncMock(return_value={"status": 0}),
    )
    monkeypatch.setattr(
        withings_plugin,
        "parse_response",
        MagicMock(return_value=[]),
    )

    publish_api_status = AsyncMock()
    publish_measurements = AsyncMock()

    monkeypatch.setattr(
        plugin,
        "_publish_api_status",
        publish_api_status,
    )
    monkeypatch.setattr(
        plugin,
        "_publish_measurements",
        publish_measurements,
    )

    await plugin._synchronize()

    publish_api_status.assert_awaited_once_with(True)
    publish_measurements.assert_awaited_once_with([])


@pytest.mark.asyncio
async def test_synchronize_propagates_api_error(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_plugin,
        "get_measurements",
        AsyncMock(side_effect=RuntimeError("Withings API unavailable")),
    )

    with pytest.raises(
        RuntimeError,
        match="Withings API unavailable",
    ):
        await plugin._synchronize()


@pytest.mark.asyncio
async def test_handle_command_ignores_command(
    plugin: WithingsPlugin,
) -> None:
    await plugin.handle_command(
        "withings/weight/set",
        "80",
    )


@pytest.mark.asyncio
async def test_start_is_idempotent_and_stop_cancels_task(
    plugin: WithingsPlugin,
    sdk: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Event()

    async def wait_for_cancellation() -> None:
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(plugin, "_synchronization_loop", wait_for_cancellation)

    await plugin.start()
    task = plugin._task

    assert task is not None
    await started.wait()

    # Een tweede start mag geen tweede task aanmaken.
    await plugin.start()
    assert plugin._task is task

    await plugin.stop()

    assert plugin._task is None
    sdk.update_state.assert_awaited_once()
    assert sdk.update_state.await_args.args[1] == "OFF"


@pytest.mark.asyncio
async def test_stop_when_already_offline_does_not_publish(
    plugin: WithingsPlugin,
    sdk: MagicMock,
) -> None:
    plugin._online = False

    await plugin.stop()

    sdk.update_state.assert_not_awaited()
    sdk.update_availability.assert_not_awaited()


@pytest.mark.asyncio
async def test_synchronization_loop_success_then_cancellation(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    synchronize = AsyncMock()
    sleep = AsyncMock(side_effect=asyncio.CancelledError)

    monkeypatch.setattr(plugin, "_synchronize", synchronize)
    monkeypatch.setattr(asyncio, "sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await plugin._synchronization_loop()

    synchronize.assert_awaited_once()
    sleep.assert_awaited_once_with(900)


@pytest.mark.asyncio
async def test_synchronization_loop_handles_errors_and_cancels(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    synchronize = AsyncMock(side_effect=RuntimeError("API error"))
    publish_api_status = AsyncMock(side_effect=ClientError("MQTT error"))

    set_availability = AsyncMock(side_effect=TimeoutError("MQTT timeout"))
    sleep = AsyncMock(side_effect=asyncio.CancelledError)

    monkeypatch.setattr(plugin, "_synchronize", synchronize)
    monkeypatch.setattr(plugin, "_publish_api_status", publish_api_status)
    monkeypatch.setattr(plugin, "_set_availability", set_availability)
    monkeypatch.setattr(asyncio, "sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await plugin._synchronization_loop()

    synchronize.assert_awaited_once()
    publish_api_status.assert_awaited_once_with(False)
    set_availability.assert_awaited_once_with(False)
    sleep.assert_awaited_once_with(900)


@pytest.mark.asyncio
async def test_synchronization_loop_propagates_cancellation(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    synchronize = AsyncMock(side_effect=asyncio.CancelledError)
    publish_api_status = AsyncMock()
    set_availability = AsyncMock()
    sleep = AsyncMock()

    monkeypatch.setattr(plugin, "_synchronize", synchronize)
    monkeypatch.setattr(plugin, "_publish_api_status", publish_api_status)
    monkeypatch.setattr(plugin, "_set_availability", set_availability)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await plugin._synchronization_loop()

    publish_api_status.assert_not_awaited()
    set_availability.assert_not_awaited()
    sleep.assert_not_awaited()


@pytest.mark.asyncio
async def test_publish_measurements_skips_definition_without_measurement_type(
    plugin: WithingsPlugin,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definition = SimpleNamespace(
        key="non_measurement_entity",
        measurement_type=None,
        position_code=None,
    )
    monkeypatch.setattr(
        withings_plugin,
        "ENTITY_DEFINITIONS",
        [definition],
    )

    await plugin._publish_measurements([])
