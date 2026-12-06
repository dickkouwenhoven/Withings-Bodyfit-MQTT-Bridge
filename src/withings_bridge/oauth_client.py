"""Withings OAuth signing, nonce retrieval and token exchange."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout

from .config import WithingsSettings, load_withings_settings
from .paths import DATA_DIR

logger = logging.getLogger(__name__)

AUTHORIZATION_CODE_FILE = DATA_DIR / ".withings_authorization_code"
TOKEN_FILE = DATA_DIR / ".withings_tokens.json"


def _write_token_file(token_data: dict[str, object]) -> None:
    """Write token data atomically with restrictive file permissions."""
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = TOKEN_FILE.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(token_data, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_file.chmod(0o600)
    temporary_file.replace(TOKEN_FILE)
    TOKEN_FILE.chmod(0o600)


def _load_withings_settings() -> WithingsSettings:
    """Load Withings settings from the central configuration."""
    try:
        return load_withings_settings()
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc


def load_settings() -> tuple[str, str, str]:
    """Load Withings API settings."""
    settings = _load_withings_settings()

    return (
        settings.client_id,
        settings.client_secret,
        settings.api_endpoint.rstrip("/"),
    )


def create_signature(
    parameters: dict[str, str],
    client_secret: str,
) -> str:
    """Create a Withings HMAC-SHA256 request signature."""
    sorted_values = ",".join(parameters[key] for key in sorted(parameters))

    return hmac.new(
        client_secret.encode("utf-8"),
        sorted_values.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


async def get_nonce() -> str:
    """Request a fresh nonce from the Withings API."""
    client_id, client_secret, api_endpoint = load_settings()

    parameters = {
        "action": "getnonce",
        "client_id": client_id,
        "timestamp": str(int(time.time())),
    }

    parameters["signature"] = create_signature(
        parameters,
        client_secret,
    )

    timeout = ClientTimeout(total=30)

    async with ClientSession(timeout=timeout) as session:
        async with session.post(
            f"{api_endpoint}/v2/signature",
            data=parameters,
        ) as response:
            logger.debug("Nonce HTTP status: %s", response.status)
            response.raise_for_status()
            data = await response.json()

    if not isinstance(data, dict):
        raise RuntimeError("Unexpected response from Withings API.")

    api_status = data.get("status")
    logger.debug("Nonce API status: %s", api_status)

    if api_status != 0:
        raise RuntimeError(f"Withings rejected the nonce request (status: {api_status}).")

    body = data.get("body")

    if not isinstance(body, dict):
        raise RuntimeError("Missing body in Withings nonce response.")

    nonce = body.get("nonce")

    if not isinstance(nonce, str) or not nonce:
        raise RuntimeError("No valid nonce received from Withings.")

    return nonce


def save_tokens(body: dict[str, object]) -> None:
    """Save OAuth tokens securely to a local JSON file."""
    expires_in = body.get("expires_in")

    if not isinstance(expires_in, int) or isinstance(expires_in, bool):
        raise RuntimeError("Invalid expires_in value.")

    now = int(time.time())

    token_data: dict[str, object] = {
        "userid": body["userid"],
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "expires_in": expires_in,
        "obtained_at": now,
        "expires_at": now + expires_in,
    }

    for key in ("scope", "csrf_token", "token_type"):
        value = body.get(key)
        if isinstance(value, str):
            token_data[key] = value

    _write_token_file(token_data)


async def refresh_access_token() -> str:
    """Refresh the Withings access token and save the rotated tokens."""

    client_id, client_secret, api_endpoint = load_settings()

    if not TOKEN_FILE.is_file():
        raise FileNotFoundError("Withings token file not found.")

    token_data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))

    if not isinstance(token_data, dict):
        raise RuntimeError("Invalid Withings token file.")

    refresh_token = token_data.get("refresh_token")

    if not isinstance(refresh_token, str) or not refresh_token:
        raise RuntimeError("No valid refresh token found.")

    parameters = {
        "action": "requesttoken",
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }

    timeout = ClientTimeout(total=30)

    async with ClientSession(timeout=timeout) as session:
        async with session.post(
            f"{api_endpoint}/v2/oauth2",
            data=parameters,
        ) as response:
            response.raise_for_status()
            data = await response.json()

    if not isinstance(data, dict) or data.get("status") != 0:
        raise RuntimeError(
            f"Withings token refresh failed: "
            f"{data.get('status') if isinstance(data, dict) else 'invalid response'}"
        )

    body = data.get("body")

    if not isinstance(body, dict):
        raise RuntimeError("Missing body in token refresh response.")

    access_token = body.get("access_token")
    new_refresh_token = body.get("refresh_token")
    expires_in = body.get("expires_in")

    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("Invalid access token in refresh response.")

    if not isinstance(expires_in, int) or isinstance(expires_in, bool):
        raise RuntimeError("Invalid expires_in in refresh response.")

    if expires_in <= 0:
        raise RuntimeError("Invalid token expiration duration.")

    if not isinstance(new_refresh_token, str) or not new_refresh_token:
        raise RuntimeError("Invalid refresh token in refresh response.")

    now = int(time.time())

    # Keep existing user information and update the rotated tokens.
    token_data.update(body)
    token_data.update(
        {
            "access_token": access_token,
            "refresh_token": new_refresh_token,
            "expires_in": expires_in,
            "obtained_at": now,
            "expires_at": now + expires_in,
        }
    )

    _write_token_file(token_data)

    logger.info("Withings access token refreshed successfully.")
    logger.info(
        "New access token expires in: %s seconds.",
        expires_in,
    )

    return access_token


async def get_valid_access_token() -> str:
    """Return a valid access token, refreshing it when necessary."""

    if not TOKEN_FILE.is_file():
        raise FileNotFoundError("Withings token file not found.")

    token_data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))

    if not isinstance(token_data, dict):
        raise RuntimeError("Invalid Withings token file.")

    expires_at = token_data.get("expires_at")

    if not isinstance(expires_at, int) or isinstance(expires_at, bool):
        raise RuntimeError("Invalid token expiration timestamp.")

    # Refresh one minute before expiration.
    if expires_at <= int(time.time()) + 60:
        return await refresh_access_token()

    access_token = token_data.get("access_token")

    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("Invalid access token.")

    return access_token


async def request_access_tokens() -> None:
    """Exchange the authorization code for OAuth tokens."""
    settings = _load_withings_settings()
    if not settings.redirect_uri:
        raise RuntimeError("WITHINGS_REDIRECT_URI is missing.")

    client_id = settings.client_id
    client_secret = settings.client_secret
    api_endpoint = settings.api_endpoint.rstrip("/")

    if not AUTHORIZATION_CODE_FILE.is_file():
        raise FileNotFoundError("Authorization code not found. Run oauth_web_flow first.")

    authorization_code = AUTHORIZATION_CODE_FILE.read_text(encoding="utf-8").strip()

    if not authorization_code:
        raise RuntimeError("The authorization code file is empty.")

    logger.info("Requesting a fresh nonce...")
    nonce = await get_nonce()
    logger.info("Nonce received.")

    # Only these three parameters are included in the signature.
    signature_parameters = {
        "action": "requesttoken",
        "client_id": client_id,
        "nonce": nonce,
    }

    signature = create_signature(
        signature_parameters,
        client_secret,
    )

    # The complete token request contains additional parameters.
    request_parameters = {
        **signature_parameters,
        "redirect_uri": settings.redirect_uri,
        "code": authorization_code,
        "grant_type": "authorization_code",
        "signature": signature,
    }

    timeout = ClientTimeout(total=30)

    logger.info("Exchanging authorization code for tokens...")

    async with ClientSession(timeout=timeout) as session:
        async with session.post(
            f"{api_endpoint}/v2/oauth2",
            data=request_parameters,
        ) as response:
            logger.debug("Token HTTP status: %s", response.status)
            response.raise_for_status()
            data = await response.json()

    if not isinstance(data, dict):
        raise RuntimeError("Unexpected response from Withings token API.")

    api_status = data.get("status")
    logger.debug("Token API status: %s", api_status)

    if api_status != 0:
        raise RuntimeError(
            f"Withings rejected the token request (status: {api_status}). "
            "The authorization code may have expired."
        )

    body = data.get("body")

    if not isinstance(body, dict):
        raise RuntimeError("Missing body in Withings token response.")

    required_fields = (
        "userid",
        "access_token",
        "refresh_token",
        "expires_in",
    )

    missing = [field for field in required_fields if field not in body]

    if missing:
        raise RuntimeError(f"Missing fields in token response: {', '.join(missing)}")

    if not isinstance(body["access_token"], str):
        raise RuntimeError("Invalid access_token in response.")

    if not isinstance(body["refresh_token"], str):
        raise RuntimeError("Invalid refresh_token in response.")

    if not isinstance(body["expires_in"], int):
        raise RuntimeError("Invalid expires_in in response.")

    if not isinstance(body["userid"], (str, int)):
        raise RuntimeError("Invalid userid in response.")

    save_tokens(body)

    AUTHORIZATION_CODE_FILE.unlink()

    logger.info("Withings token exchange successful.")
    logger.info("Withings user ID: %s", body["userid"])
    logger.info(
        "Access token expires in: %s seconds.",
        body["expires_in"],
    )
    logger.info("Tokens saved to: %s", TOKEN_FILE.name)
    logger.info("Token file permissions set to 600.")
    logger.info("Authorization code file removed.")
