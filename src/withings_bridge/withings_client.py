"""Client for retrieving measurements from the Withings Health Data API."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from aiohttp import ClientSession, ClientTimeout
from dotenv import load_dotenv

from .oauth_client import get_valid_access_token

load_dotenv()

Logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(os.getenv("WITHINGS_DATA_DIR") or Path.cwd())
TOKEN_FILE = PROJECT_ROOT / ".withings_tokens.json"
MEASUREMENTS_FILE = PROJECT_ROOT / ".withings_measurements.json"


def load_api_endpoint() -> str:
    """Load the Withings API endpoint from .env."""

    api_endpoint = os.getenv("WITHINGS_API_ENDPOINT")

    if not api_endpoint:
        raise RuntimeError("WITHINGS_API_ENDPOINT is missing from .env.")

    return api_endpoint.rstrip("/")


async def get_measurements() -> dict[str, Any]:
    """Retrieve measurements from the last 30 days."""
    access_token = await get_valid_access_token()
    api_endpoint = load_api_endpoint()

    now = datetime.now(UTC)
    enddate = int(now.timestamp())
    startdate = int((now - timedelta(days=30)).timestamp())

    parameters = {
        "action": "getmeas",
        "startdate": str(startdate),
        "enddate": str(enddate),
        "category": "1",
    }

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    timeout = ClientTimeout(total=60)

    Logger.info("Requesting measurements from Withings.")

    async with ClientSession(timeout=timeout) as session:
        async with session.post(
            f"{api_endpoint}/measure",
            data=parameters,
            headers=headers,
        ) as response:
            Logger.info(f"Measurement HTTP status: {response.status}")
            response.raise_for_status()
            result: Any = await response.json()

    if not isinstance(result, dict):
        raise RuntimeError("Unexpected response from Withings API.")

    api_status = result.get("status")
    Logger.info("Measurement API status: %s", api_status)

    if api_status != 0:
        error_message = result.get("error", "No error description supplied.")
        raise RuntimeError(f"Withings rejected the measurement request: {error_message}")

    body = result.get("body")

    if not isinstance(body, dict):
        raise RuntimeError("Missing or invalid body in API response.")

    return result
