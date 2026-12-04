"""Configuration for the Withings MQTT bridge."""

import logging
import math
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from ha_mqtt_sdk import MQTTSettings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class WithingsSettings:
    """Withings API and OAuth configuration."""

    client_id: str
    client_secret: str
    redirect_uri: str
    api_endpoint: str
    scope: str
    token_file: Path


@dataclass(frozen=True, slots=True)
class BridgeSettings:
    """Bridge runtime configuration."""

    sync_interval_seconds: int
    metrics_interval_seconds: int
    log_level: str


@dataclass(frozen=True, slots=True)
class Settings:
    """Complete application configuration."""

    withings: WithingsSettings
    mqtt: MQTTSettings
    mqtt_base_topic: str
    mqtt_qos: int
    bridge: BridgeSettings


def _required_env(name: str) -> str:
    """Return a required environment variable."""
    value = os.getenv(name)

    if value is None or not value.strip():
        raise ValueError(f"Missing required environment variable: {name}")

    return value.strip()


def _optional_env(name: str, default: str) -> str:
    """Return an optional environment variable."""
    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    return value.strip()


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable."""
    value = _optional_env(name, str(default))

    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc


def _env_float(name: str, default: float) -> float:
    """Read and validate a finite floating-point environment variable."""
    value = _optional_env(name, str(default))

    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number.") from exc

    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number.")

    return result


def _env_bool(name: str, default: bool) -> bool:
    """Read a boolean environment variable."""
    value = _optional_env(name, str(default)).lower()

    if value in {"true", "1", "yes", "on"}:
        return True

    if value in {"false", "0", "no", "off"}:
        return False

    raise ValueError(f"{name} must be true or false.")


def load_withings_settings() -> WithingsSettings:
    """Load and validate Withings API and OAuth settings."""
    load_dotenv(PROJECT_ROOT / ".env")

    return WithingsSettings(
        client_id=_required_env("WITHINGS_CLIENT_ID"),
        client_secret=_required_env("WITHINGS_CLIENT_SECRET"),
        redirect_uri=_required_env("WITHINGS_REDIRECT_URI"),
        api_endpoint=_optional_env(
            "WITHINGS_API_ENDPOINT",
            "https://wbsapi.withings.net",
        ),
        scope=_optional_env("WITHINGS_SCOPE", "user.metrics"),
        token_file=PROJECT_ROOT / ".withings_tokens.json",
    )


def load_settings() -> Settings:
    """Load and validate application settings."""
    withings = load_withings_settings()

    # MQTT configuration
    mqtt_host = _required_env("MQTT_HOST")
    mqtt_port = _env_int("MQTT_PORT", 1883)
    mqtt_qos = _env_int("MQTT_QOS", 1)
    mqtt_base_topic = _optional_env("MQTT_BASE_TOPIC", "withings")

    if not 1 <= mqtt_port <= 65535:
        raise ValueError("MQTT_PORT must be between 1 and 65535.")

    if mqtt_qos not in {0, 1, 2}:
        raise ValueError("MQTT_QOS must be 0, 1 or 2.")

    if (
        not mqtt_base_topic
        or mqtt_base_topic.startswith("/")
        or mqtt_base_topic.endswith("/")
        or "//" in mqtt_base_topic
        or "+" in mqtt_base_topic
        or "#" in mqtt_base_topic
    ):
        raise ValueError("MQTT_BASE_TOPIC must be a valid topic without wildcards.")

    mqtt_keepalive = _env_int("MQTT_KEEPALIVE", 60)

    if mqtt_keepalive < 1:
        raise ValueError("MQTT_KEEPALIVE must be positive.")

    reconnect_delay_min = _env_float(
        "MQTT_RECONNECT_DELAY_MIN",
        1.0,
    )
    reconnect_delay_max = _env_float(
        "MQTT_RECONNECT_DELAY_MAX",
        60.0,
    )

    if reconnect_delay_min <= 0:
        raise ValueError("MQTT_RECONNECT_DELAY_MIN must be positive.")

    if reconnect_delay_max < reconnect_delay_min:
        raise ValueError("MQTT_RECONNECT_DELAY_MAX must be >= MQTT_RECONNECT_DELAY_MIN.")

    mqtt = MQTTSettings(
        host=mqtt_host,
        port=mqtt_port,
        username=_optional_env("MQTT_USERNAME", "") or None,
        password=_optional_env("MQTT_PASSWORD", "") or None,
        client_id=_optional_env(
            "MQTT_CLIENT_ID",
            "withings-mqtt-bridge",
        ),
        keepalive=mqtt_keepalive,
        discovery_prefix=_optional_env(
            "MQTT_DISCOVERY_PREFIX",
            "homeassistant",
        ),
        tls=_env_bool("MQTT_TLS", False),
        reconnect=_env_bool("MQTT_RECONNECT", True),
        reconnect_delay_min=reconnect_delay_min,
        reconnect_delay_max=reconnect_delay_max,
    )

    # Bridge configuration
    sync_interval = _env_int("WITHINGS_SYNC_INTERVAL", 900)
    metrics_interval = _env_int("METRICS_INTERVAL", 300)

    if sync_interval < 60:
        raise ValueError("WITHINGS_SYNC_INTERVAL must be at least 60.")

    if metrics_interval < 1:
        raise ValueError("METRICS_INTERVAL must be positive.")

    log_level = _optional_env("LOG_LEVEL", "INFO").upper()

    if log_level not in logging.getLevelNamesMapping():
        raise ValueError(f"Invalid LOG_LEVEL: {log_level}")

    bridge = BridgeSettings(
        sync_interval_seconds=sync_interval,
        metrics_interval_seconds=metrics_interval,
        log_level=log_level,
    )

    return Settings(
        withings=withings,
        mqtt=mqtt,
        mqtt_base_topic=mqtt_base_topic,
        mqtt_qos=mqtt_qos,
        bridge=bridge,
    )
