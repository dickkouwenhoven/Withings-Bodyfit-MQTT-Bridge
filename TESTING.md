# Testing

This document describes how to run the automated tests and code quality checks for the Withings MQTT Bridge.

## Requirements

- Python 3.12, 3.13, 3.14 or 3.15.
- The project development dependencies installed.

Install the project and development dependencies:

```bash
python -m pip install -e ".[dev]"
```

## Running the tests

Run the complete test suite:

```bash
pytest
```

Run tests with verbose output:

```bash
pytest -v
```

## Test coverage

Run the tests with coverage reporting:

```bash
pytest --cov=withings_bridge --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
pytest --cov=withings_bridge --cov-report=html
```

The HTML report is written to the `htmlcov/` directory. Open `htmlcov/index.html` in a browser to inspect the results.

## Code quality checks

The project uses the following tools:

| Tool | Purpose | Command |
|---|---|---|
| Ruff | Linting | `ruff check .` |
| Ruff | Formatting validation | `ruff format --check .` |
| Mypy | Static type checking | `mypy .` |
| Pytest | Automated tests | `pytest` |

To apply Ruff formatting:

```bash
ruff format .
```

To automatically fix supported linting issues:

```bash
ruff check --fix .
```

## Running all checks

The Makefile provides a single command to run all quality checks and tests:

```bash
make check
```

This runs:

1. Ruff linting.
2. Ruff formatting validation.
3. Mypy static type checking.
4. Pytest with coverage reporting.

## Test structure

Tests are located in the `tests/` directory.

| Test file | Description |
|---|---|
| `test_config.py` | Configuration loading and validation |
| `test_entities.py` | Home Assistant entity definitions |
| `test_main.py` | Application entry point |
| `test_measurement_manager.py` | Measurement processing and normalization |
| `test_oauth_client.py` | OAuth token exchange and refresh |
| `test_oauth_client_coverage.py` | Additional OAuth coverage |
| `test_oauth_web_flow.py` | Browser-based OAuth authorization flow |
| `test_withings_client.py` | Withings API communication |
| `test_withings_plugin.py` | MQTT integration and Home Assistant publishing |

## Continuous integration

GitHub Actions runs the automated test suite for Python 3.12, 3.13, 3.14 and 3.15.

Ruff linting, formatting validation and Mypy checks run on Python 3.12.

The CI workflow is defined in:

```text
.github/workflows/ci.yml
```

## Notes

- Tests should not require real Withings credentials.
- Tests should not require a running MQTT broker.
- External API communication should be mocked in tests.
- Never commit `.env`, OAuth tokens or personal measurement data.
- Run `make check` before committing changes.