import logging
import os
import runpy
import stat
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

import withings_bridge.oauth_web_flow as oauth_web_flow


def test_load_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv("WITHINGS_SCOPE", "user.metrics")

    client_id, redirect_uri, scope = oauth_web_flow.load_settings()

    assert client_id == "test-client"
    assert redirect_uri == "http://localhost:8080/callback"
    assert scope == "user.metrics"


def test_load_settings_missing_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        oauth_web_flow,
        "load_dotenv",
        lambda *args, **kwargs: None,
    )

    for name in (
        "WITHINGS_CLIENT_ID",
        "WITHINGS_REDIRECT_URI",
        "WITHINGS_SCOPE",
    ):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(RuntimeError, match="Missing environment variables"):
        oauth_web_flow.load_settings()


@pytest.mark.asyncio
async def test_main_and_callback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv("WITHINGS_SCOPE", "user.metrics")

    authorization_code_file = tmp_path / ".withings_authorization_code"
    monkeypatch.setattr(
        oauth_web_flow,
        "AUTHORIZATION_CODE_FILE",
        authorization_code_file,
    )

    captured_apps: list[web.Application] = []

    def fake_run_app(
        app: web.Application,
        **kwargs: Any,
    ) -> None:
        captured_apps.append(app)

    monkeypatch.setattr(
        "withings_bridge.oauth_web_flow.web.run_app",
        fake_run_app,
    )

    oauth_web_flow.main()

    assert len(captured_apps) == 1

    authorization_url = next(
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(oauth_web_flow.AUTHORIZATION_URL)
    )

    parsed_url = urlparse(authorization_url)
    parameters = parse_qs(parsed_url.query)

    assert parameters["response_type"] == ["code"]
    assert parameters["client_id"] == ["test-client"]
    assert parameters["scope"] == ["user.metrics"]
    assert parameters["redirect_uri"] == ["http://localhost:8080/callback"]

    state = parameters["state"][0]
    assert state

    client = TestClient(TestServer(captured_apps[0]))
    await client.start_server()

    try:
        error_response = await client.get(
            "/callback",
            params={"state": state, "error": "access_denied"},
        )
        assert error_response.status == 400
        assert "access_denied" in await error_response.text()

        invalid_state_response = await client.get(
            "/callback",
            params={"state": "invalid-state", "code": "test-code"},
        )
        assert invalid_state_response.status == 400
        assert "Invalid state parameter" in await invalid_state_response.text()

        missing_code_response = await client.get(
            "/callback",
            params={"state": state},
        )
        assert missing_code_response.status == 400
        assert "No authorization code received" in await missing_code_response.text()

        success_response = await client.get(
            "/callback",
            params={
                "state": state,
                "code": "test-authorization-code",
            },
        )
        assert success_response.status == 200
        assert "authorization successful" in await success_response.text()

        assert authorization_code_file.read_text(encoding="utf-8") == ("test-authorization-code")
        assert stat.S_IMODE(authorization_code_file.stat().st_mode) == 0o600

    finally:
        await client.close()


def test_module_entrypoint_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv("WITHINGS_SCOPE", "user.metrics")

    def interrupt_run_app(*args: Any, **kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(
        "withings_bridge.oauth_web_flow.web.run_app",
        interrupt_run_app,
    )

    runpy.run_module(
        "withings_bridge.oauth_web_flow",
        run_name="__main__",
    )

    assert "Authorization server stopped." in caplog.text


@pytest.mark.asyncio
async def test_callback_file_write_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)

    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv("WITHINGS_SCOPE", "user.metrics")

    authorization_code_file = tmp_path / ".withings_authorization_code"
    monkeypatch.setattr(
        oauth_web_flow,
        "AUTHORIZATION_CODE_FILE",
        authorization_code_file,
    )

    captured_apps: list[web.Application] = []

    monkeypatch.setattr(
        "withings_bridge.oauth_web_flow.web.run_app",
        lambda app, **kwargs: captured_apps.append(app),
    )

    oauth_web_flow.main()

    authorization_url = next(
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(oauth_web_flow.AUTHORIZATION_URL)
    )
    parameters = parse_qs(urlparse(authorization_url).query)
    state = parameters["state"][0]

    original_fchmod = os.fchmod
    closed_descriptors: list[int] = []

    def failing_fchmod(fd: int, mode: int) -> None:
        raise OSError("Permission error")

    original_close = os.close

    def tracking_close(fd: int) -> None:
        closed_descriptors.append(fd)
        original_close(fd)

    monkeypatch.setattr(os, "fchmod", failing_fchmod)
    monkeypatch.setattr(os, "close", tracking_close)

    client = TestClient(TestServer(captured_apps[0]))
    await client.start_server()

    try:
        response = await client.get(
            "/callback",
            params={
                "state": state,
                "code": "test-authorization-code",
            },
        )

        assert response.status == 500
        assert len(closed_descriptors) == 1
        assert authorization_code_file.exists()
        assert authorization_code_file.stat().st_size == 0

    finally:
        await client.close()
        monkeypatch.setattr(os, "fchmod", original_fchmod)


def test_authorization_code_file_uses_data_dir() -> None:
    from withings_bridge.paths import DATA_DIR

    assert oauth_web_flow.AUTHORIZATION_CODE_FILE == DATA_DIR / ".withings_authorization_code"


@pytest.mark.asyncio
async def test_callback_handles_close_oserror(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        oauth_web_flow,
        "AUTHORIZATION_CODE_FILE",
        tmp_path / ".withings_authorization_code",
    )
    monkeypatch.setenv("WITHINGS_CLIENT_ID", "test-client")
    monkeypatch.setenv(
        "WITHINGS_REDIRECT_URI",
        "http://localhost:8080/callback",
    )
    monkeypatch.setenv("WITHINGS_SCOPE", "user.metrics")

    monkeypatch.setattr(
        oauth_web_flow.os,
        "fdopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("Write failed")),
    )
    monkeypatch.setattr(
        oauth_web_flow.os,
        "close",
        lambda *_args: (_ for _ in ()).throw(OSError("Close failed")),
    )

    captured_app: web.Application | None = None

    def fake_run_app(app: web.Application, **kwargs: Any) -> None:
        nonlocal captured_app
        captured_app = app

    monkeypatch.setattr(oauth_web_flow.web, "run_app", fake_run_app)

    monkeypatch.setattr(
        oauth_web_flow.secrets,
        "token_urlsafe",
        lambda *_args: "test-state",
    )

    oauth_web_flow.main()

    assert captured_app is not None

    callback = next(iter(captured_app.router.routes())).handler

    request = make_mocked_request(
        "GET",
        "/callback?state=test-state&code=test-code",
    )

    monkeypatch.setattr(
        oauth_web_flow.secrets,
        "token_urlsafe",
        lambda *_args: "test-state",
    )

    with pytest.raises(OSError, match="Write failed"):
        await callback(request)
