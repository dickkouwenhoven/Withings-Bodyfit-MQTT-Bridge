from typing import Any
from unittest.mock import AsyncMock

import pytest

import withings_bridge.withings_client as withings_client

from withings_bridge.paths import DATA_DIR


class FakeResponse:
    def __init__(
        self,
        data: object,
        status: int = 200,
        error: Exception | None = None,
    ) -> None:
        self.data = data
        self.status = status
        self.error = error

    def raise_for_status(self) -> None:
        if self.error is not None:
            raise self.error

    async def json(self) -> object:
        return self.data

    async def __aenter__(self) -> "FakeResponse":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        pass


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.url: str | None = None
        self.data: dict[str, str] | None = None
        self.headers: dict[str, str] | None = None
        self.timeout: object | None = None

    async def __aenter__(self) -> "FakeSession":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        pass

    def post(
        self,
        url: str,
        data: dict[str, str],
        headers: dict[str, str],
    ) -> FakeResponse:
        self.url = url
        self.data = data
        self.headers = headers
        return self.response


@pytest.fixture
def successful_response() -> dict[str, Any]:
    return {
        "status": 0,
        "body": {
            "measuregrps": [
                {
                    "grpid": 123456,
                    "category": 1,
                    "measures": [
                        {
                            "type": 1,
                            "value": 75000,
                            "unit": -3,
                        }
                    ],
                }
            ]
        },
    }


@pytest.mark.asyncio
async def test_get_measurements_success(
    monkeypatch: pytest.MonkeyPatch,
    successful_response: dict[str, Any],
) -> None:
    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="test-access-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )

    session = FakeSession(FakeResponse(successful_response))

    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: session,
    )

    result = await withings_client.get_measurements()

    assert result == successful_response
    assert session.url == "https://wbsapi.withings.net/measure"
    assert session.data is not None
    assert session.data["action"] == "getmeas"
    assert session.data["category"] == "1"
    assert "startdate" in session.data
    assert "enddate" in session.data
    assert session.headers is not None
    assert session.headers["Authorization"] == "Bearer test-access-token"


@pytest.mark.asyncio
async def test_get_measurements_uses_valid_access_token(
    monkeypatch: pytest.MonkeyPatch,
    successful_response: dict[str, Any],
) -> None:
    get_token = AsyncMock(return_value="refreshed-access-token")

    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        get_token,
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(FakeResponse(successful_response)),
    )

    await withings_client.get_measurements()

    get_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_measurements_api_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response: dict[str, Any] = {
        "status": 401,
        "error": "Invalid access token",
    }

    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="invalid-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(FakeResponse(response)),
    )

    with pytest.raises(RuntimeError, match="Invalid access token"):
        await withings_client.get_measurements()


@pytest.mark.asyncio
async def test_get_measurements_invalid_response_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="test-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(FakeResponse(["invalid"])),
    )

    with pytest.raises(RuntimeError, match="Unexpected response"):
        await withings_client.get_measurements()


@pytest.mark.asyncio
async def test_get_measurements_missing_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="test-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(FakeResponse({"status": 0, "body": None})),
    )

    with pytest.raises(RuntimeError, match="Missing or invalid body"):
        await withings_client.get_measurements()


@pytest.mark.asyncio
async def test_get_measurements_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="test-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(
            FakeResponse(
                {},
                error=RuntimeError("HTTP request failed"),
            )
        ),
    )

    with pytest.raises(RuntimeError, match="HTTP request failed"):
        await withings_client.get_measurements()


def test_load_api_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "WITHINGS_API_ENDPOINT",
        "https://wbsapi.withings.net/",
    )

    assert withings_client.load_api_endpoint() == "https://wbsapi.withings.net"


def test_load_api_endpoint_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WITHINGS_API_ENDPOINT", raising=False)

    with pytest.raises(
        RuntimeError,
        match="WITHINGS_API_ENDPOINT is missing",
    ):
        withings_client.load_api_endpoint()


@pytest.mark.asyncio
async def test_get_measurements_api_error_without_description(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        withings_client,
        "get_valid_access_token",
        AsyncMock(return_value="invalid-token"),
    )
    monkeypatch.setattr(
        withings_client,
        "load_api_endpoint",
        lambda: "https://wbsapi.withings.net",
    )
    monkeypatch.setattr(
        withings_client,
        "ClientSession",
        lambda **kwargs: FakeSession(FakeResponse({"status": 401})),
    )

    with pytest.raises(
        RuntimeError,
        match="No error description supplied",
    ):
        await withings_client.get_measurements()


def test_client_files_use_data_dir() -> None:
    assert withings_client.TOKEN_FILE == DATA_DIR / ".withings_tokens.json"
    assert withings_client.MEASUREMENTS_FILE == (
        DATA_DIR / ".withings_measurements.json"
    )
