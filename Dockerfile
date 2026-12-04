# Python version can be overridden at build time.
ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim

# Python runtime settings.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Application directory.
WORKDIR /app

# Install the application and its runtime dependencies.
COPY pyproject.toml .
COPY src/ ./src/

RUN pip install --no-cache-dir .

# Create a non-root application user.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

# Start the Withings MQTT bridge.
CMD ["withings-mqtt-bridge"]
