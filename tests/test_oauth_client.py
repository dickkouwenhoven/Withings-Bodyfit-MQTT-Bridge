import hashlib
import hmac
import json
import stat
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

import withings_bridge.config as config
import withings_bridge.oauth_client as oauth_client


def test_create_signature() -> None:
    parameters = {
        "client_id": "test-client",
        "action": "getnonce",
        "timestamp": "1234567890",
    }
    secret = "test-secret"

    expected_values = ",".join(parameters[key] for key in sorted(parameters))
    expected = hmac.new(
        secret.encode("utf-8"),
        expected_values.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    assert oauth_client.create_signature(parameters, secret) == expected


def test_load_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv("WITHINGS_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv(
        "WITHINGS_API_ENDPOINT",
        "https://wbsapi.withings.net/",
    )

    client_id, client_secret, endpoint = oauth_client.load_settings()

    assert client_id == "test-client"
    assert client_secret == "test-secret"
    assert endpoint == "https://wbsapi.withings.net"


def test_load_settings_missing_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        config,
        "load_dotenv",
        lambda *args, **kwargs: None,
    )

    for name in (
        "WITHINGS_CLIENT_ID",
        "WITHINGS_CLIENT_SECRET",
        "WITHINGS_REDIRECT_URI",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(
        RuntimeError,
        match="Missing required environment variable",
    ):
        oauth_client.load_settings()


def test_save_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("time.time", lambda: 1000)

    oauth_client.save_tokens(
        {
            "userid": 12345,
            "access_token": "access-test",
            "refresh_token": "refresh-test",
            "expires_in": 10800,
            "scope": "user.metrics",
        }
    )

    data = json.loads(token_file.read_text(encoding="utf-8"))

    assert data["userid"] == 12345
    assert data["access_token"] == "access-test"
    assert data["refresh_token"] == "refresh-test"
    assert data["expires_in"] == 10800
    assert data["obtained_at"] == 1000
    assert data["expires_at"] == 11800
    assert data["scope"] == "user.metrics"
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600


def test_save_tokens_rejects_invalid_expiration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oauth_client,
        "TOKEN_FILE",
        tmp_path / ".withings_tokens.json",
    )

    with pytest.raises(RuntimeError, match="expires_in"):
        oauth_client.save_tokens(
            {
                "userid": 12345,
                "access_token": "access-test",
                "refresh_token": "refresh-test",
                "expires_in": True,
            }
        )


@pytest.mark.asyncio
async def test_get_valid_access_token_returns_existing_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    token_file.write_text(
        json.dumps(
            {
                "access_token": "valid-access-token",
                "expires_at": 2000,
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("time.time", lambda: 1000)

    refresh = AsyncMock()
    monkeypatch.setattr(oauth_client, "refresh_access_token", refresh)

    token = await oauth_client.get_valid_access_token()

    assert token == "valid-access-token"
    refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_valid_access_token_refreshes_expiring_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    token_file.write_text(
        json.dumps(
            {
                "access_token": "old-access-token",
                "expires_at": 1050,
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("time.time", lambda: 1000)

    refresh = AsyncMock(return_value="new-access-token")
    monkeypatch.setattr(oauth_client, "refresh_access_token", refresh)

    token = await oauth_client.get_valid_access_token()

    assert token == "new-access-token"
    refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_valid_access_token_missing_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oauth_client,
        "TOKEN_FILE",
        tmp_path / "missing.json",
    )

    with pytest.raises(FileNotFoundError):
        await oauth_client.get_valid_access_token()


@pytest.mark.asyncio
async def test_get_valid_access_token_invalid_expiration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    token_file.write_text(
        json.dumps(
            {
                "access_token": "access-test",
                "expires_at": "invalid",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)

    with pytest.raises(RuntimeError, match="expiration timestamp"):
        await oauth_client.get_valid_access_token()


class FakeResponse:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.status = 200

    def raise_for_status(self) -> None:
        pass

    async def json(self) -> dict[str, Any]:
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
        self.data: dict[str, Any] | None = None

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
        data: dict[str, Any],
    ) -> FakeResponse:
        self.url = url
        self.data = data
        return self.response


@pytest.mark.asyncio
async def test_refresh_access_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    token_file.write_text(
        json.dumps(
            {
                "userid": 12345,
                "refresh_token": "old-refresh-token",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("time.time", lambda: 2000)

    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv("WITHINGS_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv(
        "WITHINGS_API_ENDPOINT",
        "https://wbsapi.withings.net",
    )

    response = FakeResponse(
        {
            "status": 0,
            "body": {
                "access_token": "new-access-token",
                "refresh_token": "new-refresh-token",
                "expires_in": 10800,
            },
        }
    )

    session = FakeSession(response)
    monkeypatch.setattr(
        oauth_client,
        "ClientSession",
        lambda **kwargs: session,
    )

    token = await oauth_client.refresh_access_token()

    assert token == "new-access-token"
    assert session.url == "https://wbsapi.withings.net/v2/oauth2"
    assert session.data is not None
    assert session.data["grant_type"] == "refresh_token"
    assert session.data["refresh_token"] == "old-refresh-token"

    saved_data = json.loads(token_file.read_text(encoding="utf-8"))

    assert saved_data["userid"] == 12345
    assert saved_data["access_token"] == "new-access-token"
    assert saved_data["refresh_token"] == "new-refresh-token"
    assert saved_data["expires_at"] == 12800
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600


@pytest.mark.asyncio
async def test_get_valid_access_token_invalid_token_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    token_file.write_text(
        json.dumps(["invalid"]),
        encoding="utf-8",
    )

    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)

    with pytest.raises(RuntimeError, match="Invalid Withings token file"):
        await oauth_client.get_valid_access_token()


def test_oauth_files_use_data_dir() -> None:
    from withings_bridge.paths import DATA_DIR

    assert oauth_client.AUTHORIZATION_CODE_FILE == (
        DATA_DIR / ".withings_authorization_code"
    )
    assert oauth_client.TOKEN_FILE == DATA_DIR / ".withings_tokens.json"
