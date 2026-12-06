import pytest

from withings_bridge.config import (
    load_settings,
    load_withings_settings,
)
from withings_bridge.paths import DATA_DIR


def test_load_settings() -> None:
    settings = load_settings()

    assert settings.mqtt_qos == 1
    assert settings.bridge.sync_interval_seconds == 900
    assert settings.bridge.metrics_interval_seconds == 300


def test_mqtt_base_topic_is_configured() -> None:
    settings = load_settings()

    assert settings.mqtt_base_topic == "withings"


def test_sync_interval_must_be_at_least_60(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WITHINGS_SYNC_INTERVAL", "0")

    with pytest.raises(ValueError, match="WITHINGS_SYNC_INTERVAL"):
        load_settings()


def test_metrics_interval_must_be_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("METRICS_INTERVAL", "0")

    with pytest.raises(ValueError):
        load_settings()


def test_invalid_mqtt_qos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MQTT_QOS", "3")

    with pytest.raises(ValueError):
        load_settings()


def test_invalid_mqtt_base_topic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MQTT_BASE_TOPIC", "withings/#")

    with pytest.raises(ValueError):
        load_settings()


def _prepare_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prepare an isolated environment for configuration tests."""
    monkeypatch.setattr(
        "withings_bridge.config.load_dotenv",
        lambda *_args, **_kwargs: None,
    )

    defaults = {
        "WITHINGS_CLIENT_ID": "test-client-id",
        "WITHINGS_CLIENT_SECRET": "test-client-secret",
        "WITHINGS_REDIRECT_URI": "http://localhost:8080/callback",
        "MQTT_HOST": "localhost",
        "WITHINGS_API_ENDPOINT": "https://wbsapi.withings.net",
        "WITHINGS_SCOPE": "user.metrics",
        "MQTT_PORT": "1883",
        "MQTT_QOS": "1",
        "MQTT_BASE_TOPIC": "withings",
        "MQTT_KEEPALIVE": "60",
        "MQTT_RECONNECT_DELAY_MIN": "1.0",
        "MQTT_RECONNECT_DELAY_MAX": "60.0",
        "MQTT_USERNAME": "",
        "MQTT_PASSWORD": "",
        "MQTT_CLIENT_ID": "withings-mqtt-bridge",
        "MQTT_DISCOVERY_PREFIX": "homeassistant",
        "MQTT_TLS": "false",
        "MQTT_RECONNECT": "true",
        "WITHINGS_SYNC_INTERVAL": "900",
        "METRICS_INTERVAL": "300",
        "LOG_LEVEL": "INFO",
    }

    for name, value in defaults.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize(
    "name",
    [
        "WITHINGS_CLIENT_ID",
        "WITHINGS_CLIENT_SECRET",
        "WITHINGS_REDIRECT_URI",
        "MQTT_HOST",
    ],
)
def test_required_environment_variable_missing(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.delenv(name)

    with pytest.raises(ValueError, match=name):
        load_settings()


@pytest.mark.parametrize(
    "name",
    [
        "WITHINGS_CLIENT_ID",
        "WITHINGS_CLIENT_SECRET",
        "WITHINGS_REDIRECT_URI",
        "MQTT_HOST",
    ],
)
def test_required_environment_variable_blank(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv(name, "   ")

    with pytest.raises(ValueError, match=name):
        load_settings()


def test_optional_environment_variable_blank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("WITHINGS_API_ENDPOINT", "   ")

    settings = load_settings()

    assert settings.withings.api_endpoint == "https://wbsapi.withings.net"


def test_invalid_mqtt_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_PORT", "invalid")

    with pytest.raises(ValueError, match="MQTT_PORT must be an integer"):
        load_settings()


@pytest.mark.parametrize("port", ["0", "65536"])
def test_mqtt_port_out_of_range(
    monkeypatch: pytest.MonkeyPatch,
    port: str,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_PORT", port)

    with pytest.raises(ValueError, match="MQTT_PORT"):
        load_settings()


def test_mqtt_keepalive_must_be_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_KEEPALIVE", "0")

    with pytest.raises(ValueError, match="MQTT_KEEPALIVE"):
        load_settings()


def test_invalid_reconnect_delay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_RECONNECT_DELAY_MIN", "invalid")

    with pytest.raises(ValueError, match="MQTT_RECONNECT_DELAY_MIN"):
        load_settings()


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_reconnect_delay_must_be_finite(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_RECONNECT_DELAY_MIN", value)

    with pytest.raises(ValueError, match="must be a finite number"):
        load_settings()


def test_reconnect_delay_min_must_be_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_RECONNECT_DELAY_MIN", "0")

    with pytest.raises(ValueError, match="MQTT_RECONNECT_DELAY_MIN"):
        load_settings()


def test_reconnect_delay_max_must_be_greater_than_min(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_RECONNECT_DELAY_MIN", "10")
    monkeypatch.setenv("MQTT_RECONNECT_DELAY_MAX", "5")

    with pytest.raises(ValueError, match="MQTT_RECONNECT_DELAY_MAX"):
        load_settings()


def test_invalid_mqtt_boolean(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_TLS", "maybe")

    with pytest.raises(ValueError, match="MQTT_TLS"):
        load_settings()


@pytest.mark.parametrize(
    "topic",
    [
        "/withings",
        "withings/",
        "withings//body",
        "withings/+",
        "withings/#",
    ],
)
def test_invalid_mqtt_base_topic_variants(
    monkeypatch: pytest.MonkeyPatch,
    topic: str,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("MQTT_BASE_TOPIC", topic)

    with pytest.raises(ValueError, match="MQTT_BASE_TOPIC"):
        load_settings()


def test_invalid_log_level(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("LOG_LEVEL", "NOT_A_LOG_LEVEL")

    with pytest.raises(ValueError, match="Invalid LOG_LEVEL"):
        load_settings()


def test_load_withings_settings() -> None:
    settings = load_withings_settings()

    assert settings.client_id
    assert settings.client_secret
    assert settings.redirect_uri == "http://localhost:8080/callback"
    assert settings.api_endpoint == "https://wbsapi.withings.net"
    assert settings.scope == "user.metrics"
    assert settings.token_file.name == ".withings_tokens.json"


def test_token_file_uses_data_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_environment(monkeypatch)

    settings = load_withings_settings()

    assert settings.token_file == DATA_DIR / ".withings_tokens.json"
