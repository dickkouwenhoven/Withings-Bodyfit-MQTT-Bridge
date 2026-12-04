.PHONY: install test coverage lint format format-check typecheck check \
        run oauth docker-build docker-up docker-down docker-logs clean

PYTHON := python
DOCKER_COMPOSE := docker compose

# Install application and development dependencies
install:
	$(PYTHON) -m pip install -e ".[dev]"

# Run tests
test:
	$(PYTHON) -m pytest

# Run tests with coverage
coverage:
	$(PYTHON) -m pytest --cov=withings_bridge --cov-report=term-missing

# Check code quality
lint:
	ruff check .

# Format Python code
format:
	ruff format .

# Check formatting without modifying files
format-check:
	ruff format --check .

# Run static type checking
typecheck:
	mypy .

# Run all quality checks
check: lint format-check typecheck coverage

# Start the MQTT bridge
run:
	$(PYTHON) -m withings_bridge

# Start the OAuth authorization flow
oauth:
	$(PYTHON) -m withings_bridge.oauth_web_flow

# Build Docker image
docker-build:
	$(DOCKER_COMPOSE) build

# Start the bridge
docker-up:
	$(DOCKER_COMPOSE) up -d

# Stop the bridge
docker-down:
	$(DOCKER_COMPOSE) down

# Show bridge logs
docker-logs:
	$(DOCKER_COMPOSE) logs -f withings-mqtt-bridge

# Remove generated Python artifacts
clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist *.egg-info
