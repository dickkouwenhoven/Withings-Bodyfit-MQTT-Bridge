
"""Shared application and data paths."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("WITHINGS_DATA_DIR") or PROJECT_ROOT).expanduser()
