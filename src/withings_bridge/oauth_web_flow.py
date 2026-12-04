"""Start the Withings OAuth web authorization flow."""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path
from urllib.parse import urlencode

from aiohttp import web
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

AUTHORIZATION_URL = "https://account.withings.com/oauth2_user/authorize2"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUTHORIZATION_CODE_FILE = PROJECT_ROOT / ".withings_authorization_code"


def load_settings() -> tuple[str, str, str]:
    """Load the OAuth settings from the project's .env file."""
    load_dotenv(PROJECT_ROOT / ".env")

    client_id = os.getenv("WITHINGS_CLIENT_ID")
    redirect_uri = os.getenv("WITHINGS_REDIRECT_URI")
    scope = os.getenv("WITHINGS_SCOPE")

    missing = [
        name
        for name, value in (
            ("WITHINGS_CLIENT_ID", client_id),
            ("WITHINGS_REDIRECT_URI", redirect_uri),
            ("WITHINGS_SCOPE", scope),
        )
        if not value
    ]

    if missing:
        raise RuntimeError(f"Missing environment variables in .env: {', '.join(missing)}")

    assert client_id is not None
    assert redirect_uri is not None
    assert scope is not None

    return client_id, redirect_uri, scope


def main() -> None:
    """Start the local callback server and display the authorization URL."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
    )

    client_id, redirect_uri, scope = load_settings()

    state = secrets.token_urlsafe(32)

    parameters = {
        "response_type": "code",
        "client_id": client_id,
        "scope": scope,
        "redirect_uri": redirect_uri,
        "state": state,
    }

    authorization_url = f"{AUTHORIZATION_URL}?{urlencode(parameters)}"

    async def callback(request: web.Request) -> web.Response:
        """Receive and validate the authorization callback."""
        returned_state = request.query.get("state")
        authorization_code = request.query.get("code")
        error = request.query.get("error")

        if error:
            logger.warning("Withings authorization failed: %s", error)
            return web.Response(
                text=f"Withings authorization failed: {error}",
                status=400,
            )

        if returned_state != state:
            logger.warning("Invalid OAuth state parameter. Authorization rejected.")
            return web.Response(
                text="Invalid state parameter. Authorization rejected.",
                status=400,
            )

        if not authorization_code:
            logger.warning("No authorization code received.")
            return web.Response(
                text="No authorization code received.",
                status=400,
            )

        file_descriptor = os.open(
            AUTHORIZATION_CODE_FILE,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )

        try:
            os.fchmod(file_descriptor, 0o600)
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as file:
                file.write(authorization_code)
        except Exception:
            try:
                os.close(file_descriptor)
            except OSError:
                pass
            raise

        logger.info("\nAuthorization successful.")
        logger.info(
            "Authorization code saved to: %s",
            AUTHORIZATION_CODE_FILE.name,
        )
        logger.info("The code is not displayed in the terminal.")

        return web.Response(
            text=("Withings authorization successful. You can close this browser window."),
            content_type="text/plain",
        )

    app = web.Application()
    app.router.add_get("/callback", callback)

    logger.info("\nWithings OAuth authorization")
    logger.info("============================")
    logger.info("\nOpen this URL in your browser:\n")
    logger.info("%s", authorization_url)
    logger.info("Log in to Withings and approve access to your health data.")
    logger.info("\nWaiting for the Withings callback...")
    logger.info("Callback address: %s", redirect_uri)
    logger.info("Press Ctrl+C to stop the server.")

    web.run_app(app, host="localhost", port=8080, print=None)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\nAuthorization server stopped.")
