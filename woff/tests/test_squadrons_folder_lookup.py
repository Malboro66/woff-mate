"""Startup finds the squadron files where the simulator keeps them."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import woff_watchdog
from ..config import WatchdogConfig
from ..database import DatabaseManager
from ..ingestion.snapshot import StableSnapshotReader
from ..squadron_cataloger import catalog_squadrons
from ..woff_watchdog import _find_game_folder

# Synthetic payload in the encoded shape: hex tokens, each ended by a high byte.
ENCODED = b"41\x8042\x8143\x82"


@pytest.fixture
def campaign_data(tmp_path: Path) -> Path:
    root = tmp_path / "CampaignData"
    (root / "Pilots").mkdir(parents=True)
    return root


def _start(watch_path: str, database: Path) -> None:
    config = WatchdogConfig(watch_paths=[watch_path], export_path=str(database))
    with patch.object(woff_watchdog, "Observer"):
        watchdog = woff_watchdog.WoFFWatchdog(config)
        try:
            assert watchdog.start()
        finally:
            watchdog.stop()


@pytest.mark.parametrize("suffix", ["", os.sep])
def test_startup_catalogs_squadrons_beside_the_pilots_folder(
    campaign_data: Path, tmp_path: Path, suffix: str
) -> None:
    folder = campaign_data / "Squadrons"
    folder.mkdir()
    (folder / "Esc 15.txt").write_bytes(ENCODED)
    (folder / "Esc 15.bmp").write_bytes(b"not a squadron record")
    database = tmp_path / "out" / "woff.sqlite"

    _start(str(campaign_data / "Pilots") + suffix, database)

    connection = sqlite3.connect(database)
    try:
        rows = connection.execute("SELECT id, source_file FROM squadrons").fetchall()
    finally:
        connection.close()
    assert rows == [("Esc 15", "Esc 15.txt")]


def test_squadrons_is_preferred_and_scratchpad_is_still_accepted(
    campaign_data: Path, tmp_path: Path
) -> None:
    logs = tmp_path / "Logs"
    logs.mkdir()
    watched = [str(logs), str(campaign_data / "Pilots")]
    names = ("Squadrons", "Scratchpad")
    assert _find_game_folder(watched, *names) is None

    (logs / "Scratchpad").mkdir()
    assert _find_game_folder(watched, *names) == str(logs / "Scratchpad")

    # A plain file with the name is not the folder.
    (campaign_data / "Squadrons").write_bytes(b"")
    assert _find_game_folder(watched, *names) == str(logs / "Scratchpad")

    (campaign_data / "Squadrons").unlink()
    (campaign_data / "Squadrons").mkdir()
    assert _find_game_folder(watched, *names) == str(campaign_data / "Squadrons")


class _CountingReader(StableSnapshotReader):
    """Record which files each cataloging run really reads."""

    def __init__(self) -> None:
        super().__init__(sleep=lambda _duration: None)
        self.runs: list[list[str]] = []

    def iter_stable(self, paths):
        selected = list(paths)
        self.runs.append(sorted(Path(path).name for path in selected))
        return super().iter_stable(selected)


def test_unchanged_files_are_not_read_again(campaign_data: Path, tmp_path: Path) -> None:
    folder = campaign_data / "Squadrons"
    folder.mkdir()
    first, second = folder / "Esc 15.txt", folder / "Esc 16.txt"
    first.write_bytes(ENCODED)
    second.write_bytes(ENCODED)
    reader = _CountingReader()
    both = ["Esc 15.txt", "Esc 16.txt"]

    def run(expected_runs: list[list[str]], rows: int) -> None:
        # Each run is a new start of the application.
        database = DatabaseManager(str(tmp_path / "out.sqlite"))
        try:
            catalog_squadrons(str(folder), database, reader=reader)
            with database.transaction() as connection:
                assert connection.execute(
                    "SELECT COUNT(*) FROM squadrons"
                ).fetchone() == (rows,)
        finally:
            database.close()
        assert reader.runs == expected_runs

    run([both], 2)
    run([both], 2)

    first.write_bytes(ENCODED + b"44\x83")
    run([both, both], 2)
    run([both, both], 2)

    # Same size, later time.
    first.write_bytes(ENCODED + b"45\x83")
    os.utime(first, ns=(1, first.stat().st_mtime_ns + 1_000_000_000))
    run([both, both, both], 2)

    # A rejected batch is not remembered, so it is tried again.
    (folder / "Esc 17.txt").write_bytes(b"41")
    three = both + ["Esc 17.txt"]
    run([both, both, both, three], 2)
    run([both, both, both, three, three], 2)
