"""Issue #46: squadron payloads are stored as bytes, not hexadecimal text."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..squadron_cataloger import catalog_squadrons
from ..version import SCHEMA_VERSION

EVERY_BYTE = bytes(range(256))
_DDL_35 = (
    "CREATE TABLE squadrons (id TEXT PRIMARY KEY, name TEXT, raw_data TEXT, "
    "source_file TEXT)"
)
_DDL_EXTENDED = (
    "CREATE TABLE squadrons (id TEXT PRIMARY KEY, name TEXT, "
    "raw_data TEXT /* payload */ DEFAULT NULL, source_file TEXT, "
    "custom TEXT DEFAULT 'kept')"
)


def _legacy(path: Path, rows: list[tuple], ddl: str = _DDL_35) -> None:
    DatabaseManager(str(path)).close()
    connection = sqlite3.connect(path)
    try:
        connection.execute("DROP TABLE squadrons")
        connection.execute(ddl)
        connection.executemany(
            "INSERT INTO squadrons (id, name, raw_data, source_file) "
            "VALUES (?1, ?1, ?2, ?1 || '.txt')",
            rows,
        )
        connection.execute("UPDATE meta SET value='3.5' WHERE key='schema_version'")
        connection.commit()
    finally:
        connection.close()


def _query(path: Path, sql: str) -> list[tuple]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def _payloads(path: Path) -> dict:
    return dict(_query(path, "SELECT id, raw_data FROM squadrons"))


def _backups(path: Path) -> list[Path]:
    return sorted((path.parent / ".woff-migration-backups").glob("*.backup.sqlite"))


@pytest.mark.parametrize("ddl", [_DDL_35, _DDL_EXTENDED])
def test_legacy_hex_becomes_identical_bytes_and_reopens(
    tmp_path: Path, ddl: str
) -> None:
    path = tmp_path / "legacy.sqlite"
    _legacy(path, [
        ("lower", EVERY_BYTE.hex()),
        ("upper", EVERY_BYTE.hex().upper()),
        ("empty", ""),
        ("absent", None),
        ("already-bytes", b"\x00\xff"),
    ], ddl)
    connection = sqlite3.connect(path)
    connection.execute("CREATE INDEX extension_index ON squadrons(source_file)")
    connection.commit()
    connection.close()

    DatabaseManager(str(path)).close()
    expected = {
        "lower": EVERY_BYTE, "upper": EVERY_BYTE, "empty": b"", "absent": None,
        "already-bytes": b"\x00\xff",
    }
    assert _payloads(path) == expected
    assert _query(path, "SELECT DISTINCT typeof(raw_data) FROM squadrons "
                        "WHERE raw_data IS NOT NULL") == [("blob",)]
    assert _query(path, "SELECT name, source_file FROM squadrons WHERE id='lower'") == [
        ("lower", "lower.txt")
    ]
    assert _query(path, "SELECT value FROM meta WHERE key='schema_version'") == [
        (SCHEMA_VERSION,)
    ]
    assert _query(path, "SELECT name FROM sqlite_master WHERE name='extension_index'")
    if ddl == _DDL_EXTENDED:
        assert _query(path, "SELECT DISTINCT custom FROM squadrons") == [("kept",)]
    assert _query(path, "PRAGMA integrity_check") == [("ok",)]
    assert _query(path, "PRAGMA foreign_key_check") == []

    backups = _backups(path)
    assert len(backups) == 1
    assert _payloads(backups[0])["lower"] == EVERY_BYTE.hex()
    DatabaseManager(str(path)).close()
    assert _backups(path) == backups
    assert _payloads(path) == expected


@pytest.mark.parametrize("invalid", ["ABC", "not hex", "41 42", "41\n4", "41\x0042", "é1"])
def test_invalid_text_is_kept_exactly_and_reported(
    tmp_path: Path, invalid: str, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "invalid.sqlite"
    _legacy(path, [("bad", invalid), ("good", "4142")])
    with caplog.at_level(logging.INFO, logger="WoFFWatch"):
        DatabaseManager(str(path)).close()
    assert _payloads(path) == {"bad": invalid, "good": b"AB"}
    assert "1 squadron payload(s) are not hexadecimal text" in caplog.text
    assert "not hex " not in caplog.text


def test_failed_migration_restores_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "failure.sqlite"
    _legacy(path, [("Esc 15", "4142")])

    def fail(*_args: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    assert _payloads(path) == {"Esc 15": "4142"}
    assert _query(path, "SELECT value FROM meta WHERE key='schema_version'") == [("3.5",)]
    assert len(_backups(path)) == 1

    DatabaseManager(str(path)).close()
    assert _payloads(path) == {"Esc 15": b"AB"}


def test_cataloging_after_migration_is_idempotent_and_not_amplified(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    payload = EVERY_BYTE * 1024
    folder = tmp_path / "Squadrons"
    folder.mkdir()
    (folder / "Esc 15.txt").write_bytes(b"".join(b"%X\x80" % byte for byte in payload))
    path = tmp_path / "catalog.sqlite"
    _legacy(path, [("Esc 15", payload.hex())])
    legacy_size = _query(path, "SELECT length(raw_data) FROM squadrons")

    database = DatabaseManager(str(path))
    try:
        with caplog.at_level(logging.INFO, logger="WoFFWatch"):
            catalog_squadrons(str(folder), database)
        assert "committed 0 changed rows" in caplog.text
        (folder / "Esc 16.txt").write_bytes(b"41\x8042\x81")
        catalog_squadrons(str(folder), database)
    finally:
        database.close()
    assert _payloads(path) == {"Esc 15": payload, "Esc 16": b"AB"}
    assert _query(path, "SELECT DISTINCT typeof(raw_data) FROM squadrons") == [("blob",)]
    assert legacy_size == [(2 * len(payload),)]

    fresh = tmp_path / "fresh.sqlite"
    database = DatabaseManager(str(fresh))
    database.close()
    empty_size = os.path.getsize(fresh)
    database = DatabaseManager(str(fresh))
    try:
        catalog_squadrons(str(folder), database)
    finally:
        database.close()
    assert os.path.getsize(fresh) - empty_size < 1.2 * len(payload)
