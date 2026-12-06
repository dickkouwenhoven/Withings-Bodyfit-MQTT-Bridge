"""Shared application and data paths."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = Path(os.getenv("WITHINGS_DATA_DIR") or PROJECT_ROOT).expanduser()
