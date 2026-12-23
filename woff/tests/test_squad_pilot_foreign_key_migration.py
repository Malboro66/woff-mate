"""Migration of databases written before squad_members referenced pilots.

Versions from 2026-07-30 to 2026-08-04 declared schema 3.1 without this link,
so certification rejected the database and the application could not start.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest

from ..database import DatabaseManager, SchemaCompatibilityError
from ..version import SCHEMA_VERSION


_COLUMNS = """
    id TEXT PRIMARY KEY, pilotId TEXT, rank TEXT, fName TEXT,
    sName TEXT, skill INTEGER, morale INTEGER, status TEXT, missions INTEGER,
    flminutes INTEGER, bio TEXT"""
# Definition shipped by those versions.
_HISTORICAL_DDL = (
    f"CREATE TABLE squad_members ({_COLUMNS},\n    UNIQUE(pilotId, fName, sName)\n)"
)
_DDL_WITHOUT_ANY_CONSTRAINT = f"CREATE TABLE squad_members ({_COLUMNS})"
_DDL_WITH_EXTENSIONS = (
    f"CREATE TABLE squad_members ({_COLUMNS},\n"
    "    custom TEXT DEFAULT 'kept', CHECK (skill >= 0) -- last definition\n)"
)


def _database_without_link(
    path: Path, ddl: str, *, version: str = "3.1", owner: str = "pilot-1"
) -> None:
    database = DatabaseManager(str(path))
    with database.transaction() as conn:
        conn.execute("INSERT INTO pilots (id, name) VALUES ('pilot-1', 'Test Pilot')")
    database.close()

    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("DROP TABLE squad_members")
        conn.execute(ddl)
        conn.execute(
            "INSERT INTO squad_members (id, pilotId, fName, sName, skill, status) "
            "VALUES ('wingman-a', ?, 'John', 'Smith', 4, 'Active')",
            (owner,),
        )
        conn.execute(
            "INSERT INTO wingmen_personalities (wingmanId, pilotId) "
            "VALUES ('wingman-a', 'pilot-1')"
        )
        conn.execute(
            "INSERT INTO wingmen_memory (id, wingmanId, event_type) "
            "VALUES ('memory-a', 'wingman-a', 'mission')"
        )
        conn.execute(
            "UPDATE meta SET value=? WHERE key='schema_version'", (version,)
        )
        conn.commit()
    finally:
        conn.close()


def _links(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    return [
        (row[3], row[2], row[4])
        for row in conn.execute("PRAGMA foreign_key_list(squad_members)")
    ]


def _backups(tmp_path: Path) -> list[Path]:
    return sorted((tmp_path / ".woff-migration-backups").glob("*.backup.sqlite"))


@pytest.mark.parametrize(
    "ddl", [_HISTORICAL_DDL, _DDL_WITHOUT_ANY_CONSTRAINT, _DDL_WITH_EXTENSIONS]
)
@pytest.mark.parametrize("version", ["3.1", SCHEMA_VERSION])
def test_missing_link_is_added_and_database_reopens(tmp_path, caplog, ddl, version):
    path = tmp_path / "legacy.sqlite"
    _database_without_link(path, ddl, version=version)

    with caplog.at_level(logging.INFO, logger="WoFFWatch"):
        DatabaseManager(str(path)).close()
    assert "Link between wingmen and pilots added" in caplog.text
    assert ("Unique wingman name rule" in caplog.text) is (ddl == _HISTORICAL_DDL)

    backups = _backups(tmp_path)
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as backup:
        assert _links(backup) == []
        assert backup.execute("SELECT id FROM squad_members").fetchall() == [
            ("wingman-a",)
        ]

    reopened = DatabaseManager(str(path))
    reopened.close()
    assert _backups(tmp_path) == backups

    conn = sqlite3.connect(path)
    try:
        assert _links(conn) == [("pilotId", "pilots", "id")]
        assert conn.execute(
            "SELECT id, pilotId, fName, sName, skill, status FROM squad_members"
        ).fetchall() == [("wingman-a", "pilot-1", "John", "Smith", 4, "Active")]
        assert conn.execute(
            "SELECT p.wingmanId, m.wingmanId FROM wingmen_personalities AS p, "
            "wingmen_memory AS m"
        ).fetchall() == [("wingman-a", "wingman-a")]
        assert conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone() == (SCHEMA_VERSION,)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        if ddl == _DDL_WITH_EXTENSIONS:
            assert conn.execute("SELECT custom FROM squad_members").fetchall() == [
                ("kept",)
            ]

        conn.execute("PRAGMA foreign_keys=ON")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            conn.execute(
                "INSERT INTO squad_members (id, pilotId) VALUES ('orphan', 'nobody')"
            )
    finally:
        conn.close()


def test_wingman_of_unknown_pilot_aborts_without_losing_data(tmp_path):
    path = tmp_path / "orphan.sqlite"
    _database_without_link(path, _HISTORICAL_DDL, owner="missing-pilot")

    with pytest.raises(SchemaCompatibilityError, match="1 row.*does not exist"):
        DatabaseManager(str(path))

    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT id, pilotId FROM squad_members").fetchall() == [
            ("wingman-a", "missing-pilot")
        ]
        assert _links(conn) == []
        assert conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone() == ("3.1",)
    finally:
        conn.close()
    assert len(_backups(tmp_path)) == 1
