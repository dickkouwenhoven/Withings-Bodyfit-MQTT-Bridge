
"""Tests for shared application and data paths."""

import os
import runpy
from pathlib import Path

import pytest


PATHS_FILE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "withings_bridge"
    / "paths.py"
)


def test_data_dir_is_loaded_from_dotenv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "withings-data"
    loaded_paths: list[Path] = []

    monkeypatch.delenv("WITHINGS_DATA_DIR", raising=False)

    def fake_load_dotenv(path: Path) -> None:
        loaded_paths.append(path)
        monkeypatch.setenv("WITHINGS_DATA_DIR", str(data_dir))

    monkeypatch.setattr("dotenv.load_dotenv", fake_load_dotenv)

    namespace = runpy.run_path(str(PATHS_FILE))

    assert namespace["DATA_DIR"] == data_dir
    assert loaded_paths == [namespace["PROJECT_ROOT"] / ".env"]


def test_data_dir_defaults_to_project_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WITHINGS_DATA_DIR", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *_args, **_kwargs: None)

    namespace = runpy.run_path(str(PATHS_FILE))

    assert namespace["DATA_DIR"] == namespace["PROJECT_ROOT"]


def test_data_dir_expands_user_home(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("WITHINGS_DATA_DIR", "~/.withings-data")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *_args, **_kwargs: None)

    namespace = runpy.run_path(str(PATHS_FILE))

    assert namespace["DATA_DIR"] == tmp_path / ".withings-data"
