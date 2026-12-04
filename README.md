# Withings MQTT Bridge

A Python application that retrieves body measurement data from the Withings Health Data API and publishes it to an MQTT broker for automatic discovery and integration with Home Assistant.

## Features

- OAuth 2.0 authentication with Withings.
- Automatic access-token refresh.
- Retrieval and normalization of body measurements.
- MQTT publishing with Home Assistant MQTT Discovery.
- 32 Home Assistant entities:
  - 13 general body measurement sensors.
  - 15 segmental measurement sensors.
  - 4 diagnostic entities.
- Separate measurements for the right arm, left arm, right leg, left leg and torso.
- Configurable MQTT connection and reconnection settings.
- Configurable synchronization interval.
- Docker deployment support.

## Requirements

- Python 3.12, 3.13, 3.14 or 3.15.
- A Withings account and a registered application in the [Withings Developer Portal](https://developer.withings.com/).
- An MQTT broker.
- Home Assistant with MQTT integration enabled.

## Installation

Clone the repository:

```bash
git clone https://github.com/dickkouwenhoven/Withings-Bodyfit-MQTT-Bridge.git
cd Withings-Bodyfit-MQTT-Bridge
```

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

Install the application and development dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Configuration

Create a `.env` file from the example:

```bash
cp .env.example .env
```

Configure the required Withings credentials:

```dotenv
WITHINGS_CLIENT_ID=your_client_id
WITHINGS_CLIENT_SECRET=your_client_secret
WITHINGS_REDIRECT_URI=http://localhost:8080/callback
```

Configure the MQTT connection:

```dotenv
MQTT_HOST=192.168.2.161
MQTT_PORT=1883
MQTT_USERNAME=
MQTT_PASSWORD=
```

Adjust the remaining settings in `.env` as required.

**Important:** Keep `.env` and the generated Withings token files private. They contain credentials and authorization data and should never be committed to version control.

## Withings authorization

Before starting the bridge for the first time, authorize the application with Withings.

Start the OAuth authorization flow:

```bash
withings-oauth
```

Open the authorization URL displayed in the terminal and approve access to your Withings data.

After successful authorization, the application exchanges the authorization code for access and refresh tokens. These are stored locally in `.withings_tokens.json`.

The authorization flow uses the redirect URI configured in your Withings Developer Portal and `.env` file.

## Running the bridge

Start the application:

```bash
withings-mqtt-bridge
```

Alternatively, run it as a Python module:

```bash
python -m withings_bridge
```

The bridge retrieves measurements from Withings and publishes the corresponding sensor states and Home Assistant discovery configuration through MQTT.

## Home Assistant entities

The bridge publishes 32 entities.

### General measurements

| Measurement | Entity ID |
|---|---|
| Weight | `sensor.withings_weight` |
| Height | `sensor.withings_height` |
| Fat-free mass | `sensor.withings_fat_free_mass` |
| Body fat percentage | `sensor.withings_body_fat_percentage` |
| Fat mass | `sensor.withings_fat_mass` |
| Muscle mass | `sensor.withings_muscle_mass` |
| Hydration | `sensor.withings_hydration` |
| Bone mass | `sensor.withings_bone_mass` |
| Extracellular water | `sensor.withings_extracellular_water` |
| Intracellular water | `sensor.withings_intracellular_water` |
| Visceral fat | `sensor.withings_visceral_fat` |
| Basal metabolic rate | `sensor.withings_basal_metabolic_rate` |
| Metabolic age | `sensor.withings_metabolic_age` |

### Segmental measurements

The bridge publishes three measurement types for each of the following body positions:

- Right arm
- Left arm
- Right leg
- Left leg
- Torso

The measurement types are:

- Fat-free mass
- Fat mass
- Muscle mass

Segmental measurements remain separate. The bridge does not aggregate left and right limb measurements.

### Diagnostic entities

- `sensor.withings_last_measurement`
- `sensor.withings_last_synchronization`
- `binary_sensor.withings_api_status`
- `sensor.withings_measurement_count`

Home Assistant discovers the entities automatically through MQTT Discovery.

## Docker deployment

The project includes a `Dockerfile` and `docker-compose.yml` for container deployment.

Build and start the application:

```bash
docker compose build
docker compose up -d
```

View the application logs:

```bash
docker compose logs -f withings-mqtt-bridge
```

Stop the application:

```bash
docker compose down
```

Make sure the MQTT broker is reachable from the Docker container. When the bridge and Mosquitto broker share the same Docker network, use the broker's service or container name as `MQTT_HOST`.

## Development

Install the development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the automated checks:

```bash
make check
```

The checks include:

- Ruff linting.
- Ruff formatting validation.
- Mypy static type checking.
- Pytest with coverage reporting.

Run the tests separately:

```bash
pytest
```

Run tests with coverage:

```bash
pytest --cov=withings_bridge --cov-report=term-missing
```

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.