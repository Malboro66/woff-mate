"""Startup finds the squadron files where the simulator keeps them."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import woff_watchdog
from ..config import WatchdogConfig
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
