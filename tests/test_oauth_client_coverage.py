import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from withings_bridge import config, oauth_client
from withings_bridge.config import WithingsSettings


def install_api_response(
    monkeypatch: pytest.MonkeyPatch,
    payload: object,
) -> tuple[MagicMock, MagicMock]:
    response = MagicMock()
    response.status = 200
    response.raise_for_status = MagicMock()
    response.json = AsyncMock(return_value=payload)

    response_context = MagicMock()
    response_context.__aenter__ = AsyncMock(return_value=response)
    response_context.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.post = MagicMock(return_value=response_context)

    session_context = MagicMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=None)

    monkeypatch.setattr(
        oauth_client,
        "ClientSession",
        MagicMock(return_value=session_context),
    )

    return session, response


def install_settings(
    monkeypatch: pytest.MonkeyPatch,
    redirect_uri: str = "http://localhost:8080/callback",
) -> None:
    settings = WithingsSettings(
        client_id="client-id",
        client_secret="client-secret",
        redirect_uri=redirect_uri,
        api_endpoint="https://api.example",
        scope="user.metrics",
        token_file=Path(".withings_tokens.json"),
    )

    monkeypatch.setattr(
        oauth_client,
        "_load_withings_settings",
        lambda: settings,
    )


def write_token_file(
    path: Path,
    token_data: object,
) -> None:
    path.write_text(json.dumps(token_data), encoding="utf-8")


def test_load_settings_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "load_dotenv", MagicMock())

    monkeypatch.setenv("WITHINGS_CLIENT_ID", "client-id")
    monkeypatch.setenv("WITHINGS_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("WITHINGS_API_ENDPOINT", "https://api.example/")

    assert oauth_client.load_settings() == (
        "client-id",
        "client-secret",
        "https://api.example",
    )


def test_load_settings_missing_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "load_dotenv", MagicMock())

    monkeypatch.delenv("WITHINGS_CLIENT_ID", raising=False)
    monkeypatch.delenv("WITHINGS_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("WITHINGS_API_ENDPOINT", raising=False)

    with pytest.raises(
        RuntimeError,
        match="Missing required environment variable",
    ):
        oauth_client.load_settings()


def test_write_token_file_sets_restrictive_permissions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / ".withings_tokens.json"
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)

    oauth_client._write_token_file({"access_token": "access"})

    assert json.loads(token_file.read_text(encoding="utf-8")) == {"access_token": "access"}
    assert token_file.stat().st_mode & 0o777 == 0o600
    assert not token_file.with_suffix(".tmp").exists()


def test_save_tokens_rejects_boolean_expiration() -> None:
    with pytest.raises(RuntimeError, match="Invalid expires_in"):
        oauth_client.save_tokens(
            {
                "userid": 123,
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": True,
            }
        )


@pytest.mark.asyncio
async def test_get_nonce_success(monkeypatch: pytest.MonkeyPatch) -> None:
    install_settings(monkeypatch)
    session, _ = install_api_response(
        monkeypatch,
        {"status": 0, "body": {"nonce": "nonce-value"}},
    )
    monkeypatch.setattr("withings_bridge.oauth_client.time.time", lambda: 1234)
    signature = MagicMock(return_value="signature")
    monkeypatch.setattr(oauth_client, "create_signature", signature)

    result = await oauth_client.get_nonce()

    assert result == "nonce-value"
    signature.assert_called_once_with(
        {
            "action": "getnonce",
            "client_id": "client-id",
            "timestamp": "1234",
            "signature": "signature",
        },
        "client-secret",
    )
    session.post.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (None, "Unexpected response"),
        ({"status": 1}, "rejected the nonce request"),
        ({"status": 0}, "Missing body"),
        ({"status": 0, "body": []}, "Missing body"),
        ({"status": 0, "body": {"nonce": ""}}, "No valid nonce"),
        ({"status": 0, "body": {"nonce": 123}}, "No valid nonce"),
    ],
)
async def test_get_nonce_rejects_invalid_responses(
    monkeypatch: pytest.MonkeyPatch,
    payload: object,
    message: str,
) -> None:
    install_settings(monkeypatch)
    install_api_response(monkeypatch, payload)

    with pytest.raises(RuntimeError, match=message):
        await oauth_client.get_nonce()


@pytest.mark.asyncio
async def test_refresh_access_token_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(
        token_file,
        {"userid": 123, "refresh_token": "old-refresh"},
    )
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr(oauth_client, "_write_token_file", MagicMock())
    monkeypatch.setattr("withings_bridge.oauth_client.time.time", lambda: 1234)
    install_settings(monkeypatch)

    session, _ = install_api_response(
        monkeypatch,
        {
            "status": 0,
            "body": {
                "access_token": "new-access",
                "refresh_token": "new-refresh",
                "expires_in": 3600,
            },
        },
    )

    result = await oauth_client.refresh_access_token()

    assert result == "new-access"
    session.post.assert_called_once()
    saved_data = json.loads(token_file.read_text(encoding="utf-8"))
    assert saved_data["userid"] == 123


@pytest.mark.asyncio
async def test_refresh_access_token_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        oauth_client,
        "TOKEN_FILE",
        tmp_path / "missing.json",
    )
    install_settings(monkeypatch)

    with pytest.raises(FileNotFoundError, match="token file not found"):
        await oauth_client.refresh_access_token()


@pytest.mark.asyncio
async def test_refresh_access_token_invalid_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, [])
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    install_settings(monkeypatch)

    with pytest.raises(RuntimeError, match="Invalid Withings token file"):
        await oauth_client.refresh_access_token()


@pytest.mark.asyncio
async def test_refresh_access_token_missing_refresh_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, {"userid": 123})
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    install_settings(monkeypatch)

    with pytest.raises(RuntimeError, match="No valid refresh token"):
        await oauth_client.refresh_access_token()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (None, "token refresh failed"),
        ({"status": 1}, "token refresh failed"),
        ({"status": 0}, "Missing body"),
        ({"status": 0, "body": []}, "Missing body"),
        (
            {"status": 0, "body": {"access_token": "", "refresh_token": "r", "expires_in": 10}},
            "Invalid access token",
        ),
        (
            {"status": 0, "body": {"access_token": "a", "refresh_token": "r", "expires_in": True}},
            "Invalid expires_in",
        ),
        (
            {"status": 0, "body": {"access_token": "a", "refresh_token": "r", "expires_in": 0}},
            "expiration duration",
        ),
        (
            {"status": 0, "body": {"access_token": "a", "refresh_token": "", "expires_in": 10}},
            "Invalid refresh token",
        ),
    ],
)
async def test_refresh_access_token_rejects_invalid_responses(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    payload: object,
    message: str,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, {"refresh_token": "old-refresh"})
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    install_settings(monkeypatch)
    install_api_response(monkeypatch, payload)

    with pytest.raises(RuntimeError, match=message):
        await oauth_client.refresh_access_token()


@pytest.mark.asyncio
async def test_get_valid_access_token_returns_existing_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(
        token_file,
        {"access_token": "valid-access", "expires_at": 2000},
    )
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("withings_bridge.oauth_client.time.time", lambda: 1000)

    assert await oauth_client.get_valid_access_token() == "valid-access"


@pytest.mark.asyncio
async def test_get_valid_access_token_refreshes_expiring_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, {"expires_at": 1050})
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("withings_bridge.oauth_client.time.time", lambda: 1000)

    refresh = AsyncMock(return_value="refreshed-access")
    monkeypatch.setattr(oauth_client, "refresh_access_token", refresh)

    assert await oauth_client.get_valid_access_token() == "refreshed-access"
    refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_valid_access_token_rejects_invalid_expiration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, {"expires_at": True})
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)

    with pytest.raises(RuntimeError, match="Invalid token expiration timestamp"):
        await oauth_client.get_valid_access_token()


@pytest.mark.asyncio
async def test_get_valid_access_token_rejects_missing_access_token(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    token_file = tmp_path / "tokens.json"
    write_token_file(token_file, {"expires_at": 2000})
    monkeypatch.setattr(oauth_client, "TOKEN_FILE", token_file)
    monkeypatch.setattr("withings_bridge.oauth_client.time.time", lambda: 1000)

    with pytest.raises(RuntimeError, match="Invalid access token"):
        await oauth_client.get_valid_access_token()


@pytest.mark.asyncio
async def test_request_access_tokens_success(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    code_file = tmp_path / "authorization_code"
    code_file.write_text("authorization-code\n", encoding="utf-8")
    monkeypatch.setattr(oauth_client, "AUTHORIZATION_CODE_FILE", code_file)
    monkeypatch.setattr(oauth_client, "save_tokens", MagicMock())
    monkeypatch.setenv("WITHINGS_REDIRECT_URI", "http://localhost:8080/callback")
    install_settings(monkeypatch)

    nonce = AsyncMock(return_value="nonce-value")
    monkeypatch.setattr(oauth_client, "get_nonce", nonce)
    install_api_response(
        monkeypatch,
        {
            "status": 0,
            "body": {
                "userid": 123,
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": 3600,
            },
        },
    )

    await oauth_client.request_access_tokens()

    nonce.assert_awaited_once()
    assert not code_file.exists()


@pytest.mark.asyncio
async def test_request_access_tokens_missing_code_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        oauth_client,
        "AUTHORIZATION_CODE_FILE",
        tmp_path / "missing-code",
    )
    install_settings(monkeypatch)

    with pytest.raises(FileNotFoundError, match="Authorization code not found"):
        await oauth_client.request_access_tokens()


@pytest.mark.asyncio
async def test_request_access_tokens_empty_code_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    code_file = tmp_path / "authorization_code"
    code_file.write_text("  \n", encoding="utf-8")
    monkeypatch.setattr(oauth_client, "AUTHORIZATION_CODE_FILE", code_file)
    install_settings(monkeypatch)

    with pytest.raises(RuntimeError, match="authorization code file is empty"):
        await oauth_client.request_access_tokens()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (None, "Unexpected response"),
        ({"status": 1}, "rejected the token request"),
        ({"status": 0}, "Missing body"),
        ({"status": 0, "body": []}, "Missing body"),
        (
            {"status": 0, "body": {"userid": 123}},
            "Missing fields in token response",
        ),
        (
            {
                "status": 0,
                "body": {
                    "userid": 123,
                    "access_token": 123,
                    "refresh_token": "refresh",
                    "expires_in": 3600,
                },
            },
            "Invalid access_token",
        ),
        (
            {
                "status": 0,
                "body": {
                    "userid": 123,
                    "access_token": "access",
                    "refresh_token": 123,
                    "expires_in": 3600,
                },
            },
            "Invalid refresh_token",
        ),
        (
            {
                "status": 0,
                "body": {
                    "userid": 123,
                    "access_token": "access",
                    "refresh_token": "refresh",
                    "expires_in": "3600",
                },
            },
            "Invalid expires_in",
        ),
        (
            {
                "status": 0,
                "body": {
                    "userid": [],
                    "access_token": "access",
                    "refresh_token": "refresh",
                    "expires_in": 3600,
                },
            },
            "Invalid userid",
        ),
    ],
)
async def test_request_access_tokens_rejects_invalid_responses(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    payload: object,
    message: str,
) -> None:
    code_file = tmp_path / "authorization_code"
    code_file.write_text("authorization-code", encoding="utf-8")
    monkeypatch.setattr(oauth_client, "AUTHORIZATION_CODE_FILE", code_file)
    monkeypatch.setenv("WITHINGS_REDIRECT_URI", "http://localhost:8080/callback")
    install_settings(monkeypatch)
    monkeypatch.setattr(
        oauth_client,
        "get_nonce",
        AsyncMock(return_value="nonce-value"),
    )
    install_api_response(monkeypatch, payload)

    with pytest.raises(RuntimeError, match=message):
        await oauth_client.request_access_tokens()


@pytest.mark.asyncio
async def test_request_access_tokens_missing_redirect_uri(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    code_file = tmp_path / "authorization_code"
    code_file.write_text("authorization-code", encoding="utf-8")

    monkeypatch.setattr(
        oauth_client,
        "AUTHORIZATION_CODE_FILE",
        code_file,
    )
    install_settings(monkeypatch, redirect_uri="")

    with pytest.raises(
        RuntimeError,
        match="WITHINGS_REDIRECT_URI is missing",
    ):
        await oauth_client.request_access_tokens()
