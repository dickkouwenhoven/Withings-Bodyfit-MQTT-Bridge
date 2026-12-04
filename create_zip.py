from __future__ import annotations

import os
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
ZIP_PATH = PROJECT_ROOT.parent / f"{PROJECT_ROOT.name}.zip"

EXCLUDED_DIRS = {
    # Python- en IDE-overhead
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".idea",
    # Build- en package bestanden
    "build",
    "dist",
    "htmlcov",
    "node_modules",
    # Data en runtime-uitvoer
    "data",
    "output",
    "logs",
    "log",
    "downloads",
    "tmp",
    "temp",
}

EXCLUDED_FILES = {
    ".DS_Store",
    ".coverage",
    ".env",
    ".withings_tokens.json",
    ".withings_measurements.json",
    ".withings_measurements_normalized.json",
    ".withings_authorization_code",
}

EXCLUDED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".zip",
}


def should_exclude_file(path: Path) -> bool:
    """Controleer of een bestand moet worden uitgesloten."""
    name = path.name

    if name in EXCLUDED_FILES:
        return True

    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True

    if name.endswith((".egg-info", ".dist-info")):
        return True

    # Behoud alleen het voorbeeldbestand van de omgevings-configuratie.
    if name.startswith(".env.") and name != ".env.example":
        return True

    return False


def create_zip() -> None:
    """Maak een ZIP zonder ontwikkelbestanden."""
    print(f"Projectmap: {PROJECT_ROOT}", flush=True)
    print(f"ZIP-bestand: {ZIP_PATH}", flush=True)
    print("Bestanden verzamelen...", flush=True)

    included = 0
    skipped = 0

    # Eerst bestanden verzamelen; uitgesloten mappen worden niet doorzocht.
    files_to_zip: list[Path] = []

    for current_dir, dirs, files in os.walk(
        PROJECT_ROOT,
        followlinks=False,
    ):
        current_path = Path(current_dir)

        # Verwijder uitgesloten mappen uit de zoek-route.
        dirs[:] = sorted(
            directory
            for directory in dirs
            if directory not in EXCLUDED_DIRS
            and not directory.endswith((".egg-info", ".dist-info"))
            and not (current_path / directory).is_symlink()
        )

        for filename in files:
            path = current_path / filename

            if path.is_symlink() or should_exclude_file(path):
                skipped += 1
                continue

            files_to_zip.append(path)

    print(
        f"{len(files_to_zip)} bestanden gevonden. ZIP maken...",
        flush=True,
    )

    # Schrijf pas nadat de inventarisatie klaar is.
    with zipfile.ZipFile(
        ZIP_PATH,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
        allowZip64=True,
    ) as archive:
        total = len(files_to_zip)

        for index, path in enumerate(files_to_zip, start=1):
            archive.write(
                path,
                arcname=path.relative_to(PROJECT_ROOT),
            )
            included += 1

            if index % 25 == 0 or index == total:
                print(
                    f"Voortgang: {index}/{total} bestanden",
                    flush=True,
                )

    print("\nZIP-bestand aangemaakt.", flush=True)
    print(f"Locatie: {ZIP_PATH}", flush=True)
    print(f"Opgenomen: {included}", flush=True)
    print(f"Overgeslagen: {skipped}", flush=True)
    print(
        f"Grootte: {ZIP_PATH.stat().st_size / (1024 * 1024):.2f} MB",
        flush=True,
    )


if __name__ == "__main__":
    create_zip()
