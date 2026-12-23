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


def test_startup_prefers_squadrons_when_both_folders_exist(
    campaign_data: Path, tmp_path: Path
) -> None:
    for folder, squadron in (("Squadrons", "Esc 15"), ("Scratchpad", "Esc 99")):
        (campaign_data / folder).mkdir()
        (campaign_data / folder / f"{squadron}.txt").write_bytes(ENCODED)
    path = tmp_path / "out" / "woff.sqlite"
    _start(str(campaign_data / "Pilots"), path)
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("SELECT id FROM squadrons").fetchall() == [("Esc 15",)]
    finally:
        connection.close()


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


class _Starts:
    """Catalog one folder as successive starts of the application."""

    def __init__(self, folder: Path, database: Path) -> None:
        folder.mkdir(exist_ok=True)
        self.folder = folder
        self.path = database
        self.reader = _CountingReader()

    def write(self, name: str, data: bytes, modified_ns: int = 10**18) -> None:
        path = self.folder / name
        path.write_bytes(data)
        os.utime(path, ns=(modified_ns, modified_ns))

    def reads(self) -> bool:
        """Start once and tell whether the files were read."""
        before = len(self.reader.runs)
        database = DatabaseManager(str(self.path))
        try:
            catalog_squadrons(str(self.folder), database, reader=self.reader)
        finally:
            database.close()
        return len(self.reader.runs) > before

    def sql(self, statement: str) -> list[tuple]:
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                return connection.execute(statement).fetchall()
        finally:
            connection.close()

    def payloads(self) -> dict:
        return dict(self.sql("SELECT id, raw_data FROM squadrons"))


@pytest.fixture
def starts(campaign_data: Path, tmp_path: Path) -> _Starts:
    result = _Starts(campaign_data / "Squadrons", tmp_path / "out.sqlite")
    result.write("Esc 15.txt", ENCODED)
    result.write("Esc 16.txt", ENCODED)
    assert result.reads()
    assert not result.reads()
    return result


def test_a_change_of_name_size_or_time_is_read_again(starts: _Starts) -> None:
    starts.write("Esc 15.txt", ENCODED + b"44\x83")  # size only
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABCD"
    assert not starts.reads()

    starts.write("Esc 15.txt", ENCODED + b"45\x83", 10**18 + 100)  # time only
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABCE"
    assert not starts.reads()

    (starts.folder / "Esc 16.txt").rename(starts.folder / "Esc 17.txt")  # name only
    assert starts.reads()
    assert "Esc 17" in starts.payloads()
    assert not starts.reads()


def test_file_renamed_to_a_cataloged_name_is_read(starts: _Starts) -> None:
    # Same size and time everywhere, and every name already has its row.
    starts.write("Esc 16.txt", b"44\x8045\x8146\x82", 10**18 + 100)
    assert starts.reads()
    (starts.folder / "Esc 15.txt").unlink()
    starts.write("Esc 16.txt", b"44\x8045\x8146\x82")
    assert starts.reads()
    (starts.folder / "Esc 16.txt").rename(starts.folder / "Esc 15.txt")
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"DEF"


def test_unreadable_catalog_is_reported_without_escaping(
    starts: _Starts, caplog: pytest.LogCaptureFixture
) -> None:
    database = DatabaseManager(str(starts.path))
    try:
        with database.transaction() as connection:
            connection.execute("ALTER TABLE squadrons RENAME TO moved")
        catalog_squadrons(str(starts.folder), database, reader=starts.reader)
        with database.transaction() as connection:
            assert connection.execute("SELECT COUNT(*) FROM moved").fetchone() == (2,)
    finally:
        database.close()
    assert "squadron-catalog batch rejected: sqlite-read" in caplog.text


@pytest.mark.parametrize("damage", [
    "DELETE FROM squadrons WHERE id = 'Esc 15'",
    "DELETE FROM squadrons",
    "UPDATE squadrons SET raw_data = NULL WHERE id = 'Esc 15'",
])
def test_missing_rows_are_restored_from_unchanged_files(
    starts: _Starts, damage: str
) -> None:
    starts.sql(damage)
    assert starts.reads()
    assert starts.payloads() == {"Esc 15": b"ABC", "Esc 16": b"ABC"}
    assert not starts.reads()


@pytest.mark.parametrize("rejected", [b"41", b"41\x8042\x81"])
def test_rejected_batch_is_tried_again(starts: _Starts, rejected: bytes) -> None:
    # The first is refused while decoding; the second, shorter, while writing.
    starts.write("Esc 15.txt", rejected)
    assert starts.reads()
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABC"
    starts.write("Esc 15.txt", ENCODED + b"44\x83")
    assert starts.reads()
    assert not starts.reads()


@pytest.mark.parametrize("trigger", [
    "BEFORE UPDATE ON squadrons",
    "BEFORE INSERT ON meta WHEN NEW.key LIKE 'squadron_catalog%'",
])
def test_batch_and_its_listing_commit_together(starts: _Starts, trigger: str) -> None:
    starts.write("Esc 15.txt", ENCODED + b"44\x83")
    meta = "SELECT value FROM meta WHERE key LIKE 'squadron_catalog%'"
    remembered = starts.sql(meta)
    starts.sql(
        f"CREATE TRIGGER fail {trigger} BEGIN SELECT RAISE(ABORT, 'injected'); END"
    )
    # The manager refreshes its own meta rows, which the trigger leaves alone.
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABC"
    assert starts.sql(meta) == remembered

    starts.sql("DROP TRIGGER fail")
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABCD"


def test_listing_describes_the_generation_that_was_read(starts: _Starts) -> None:
    original, newer = ENCODED + b"44\x83", ENCODED + b"45\x83"
    starts.write("Esc 15.txt", original)
    observe = starts.reader.iter_stable

    def change_before_reading(paths):
        starts.write("Esc 15.txt", newer, 10**18 + 100)
        return observe(paths)

    starts.reader.iter_stable = change_before_reading  # type: ignore[method-assign]
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABCE"
    starts.reader.iter_stable = observe  # type: ignore[method-assign]
    assert not starts.reads()

    # The older file returns with its own time.
    starts.write("Esc 15.txt", original)
    assert starts.reads()
    assert starts.payloads()["Esc 15"] == b"ABCD"


def test_same_listing_in_another_folder_is_read(starts: _Starts) -> None:
    other = _Starts(starts.folder.with_name("Scratchpad"), starts.path)
    other.write("Esc 15.txt", b"44\x8045\x8146\x82")
    other.write("Esc 16.txt", ENCODED)
    assert other.reads()
    assert other.payloads()["Esc 15"] == b"DEF"
