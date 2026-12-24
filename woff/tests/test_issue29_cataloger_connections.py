"""Issue #29: catalogers write through the central connection policy."""

from __future__ import annotations

import ast
import sqlite3
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import woff_watchdog
from ..config import WatchdogConfig
from ..database import DatabaseManager
from ..medal_cataloger import catalog_medals
from ..squadron_cataloger import catalog_squadrons

PACKAGE = Path(__file__).resolve().parents[1]
ENCODED = b"41\x8042\x8143\x82"


@pytest.fixture
def database(tmp_path: Path) -> Iterator[DatabaseManager]:
    manager = DatabaseManager(str(tmp_path / "catalog.sqlite"))
    try:
        yield manager
    finally:
        manager.close()


@pytest.fixture
def medals(tmp_path: Path) -> Path:
    folder = tmp_path / "Medals"
    folder.mkdir()
    for name in ("(Britain) Military Cross.bmp", "(France) Croix.BMP", "notes.txt"):
        (folder / name).write_bytes(b"")
    return folder


@pytest.fixture
def squadrons(tmp_path: Path) -> Path:
    folder = tmp_path / "Squadrons"
    folder.mkdir()
    (folder / "Esc 15.txt").write_bytes(ENCODED)
    return folder


def _committed(database: DatabaseManager, table: str) -> list[tuple]:
    connection = sqlite3.connect(database.db_path)
    try:
        return connection.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    finally:
        connection.close()


def _assert_sound(database: DatabaseManager) -> None:
    connection = sqlite3.connect(database.db_path)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_startup_catalogs_through_its_own_database_and_reopens(
    medals: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "Scratchpad"
    folder.mkdir()
    (folder / "Esc 15.txt").write_bytes(ENCODED)
    config = WatchdogConfig(
        watch_paths=[str(tmp_path)],
        export_path=str(tmp_path.with_name(tmp_path.name + "-out") / "woff.sqlite"),
    )
    for _ in range(2):
        with patch.object(woff_watchdog, "Observer"):
            watchdog = woff_watchdog.WoFFWatchdog(config)
            try:
                assert watchdog.start()
            finally:
                watchdog.stop()
        assert len(_committed(watchdog.db_manager, "medals_catalog")) == 2
        assert len(_committed(watchdog.db_manager, "squadrons")) == 1
        _assert_sound(watchdog.db_manager)


def test_medals_are_cataloged_once(database: DatabaseManager, medals: Path) -> None:
    catalog_medals(str(medals), database)
    rows = _committed(database, "medals_catalog")
    assert rows == [
        ("britain_military_cross", "Britain", "Military Cross",
         "(Britain) Military Cross.bmp"),
        ("france_croix", "France", "Croix", "(France) Croix.BMP"),
    ]
    catalog_medals(str(medals), database)
    assert _committed(database, "medals_catalog") == rows


def test_medal_batch_failure_leaves_no_partial_rows(
    database: DatabaseManager, medals: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "woff.medal_cataloger.os.listdir",
        lambda _path: ["(Britain) Military Cross.bmp", "(France) Croix.bmp"],
    )
    with database.transaction() as connection:
        connection.execute(
            "CREATE TRIGGER reject_second BEFORE INSERT ON medals_catalog "
            "WHEN NEW.country = 'France' "
            "BEGIN SELECT RAISE(ABORT, 'injected failure'); END"
        )
    with pytest.raises(sqlite3.Error):
        catalog_medals(str(medals), database)
    assert _committed(database, "medals_catalog") == []
    _assert_sound(database)

    # The manager stays usable for the next batch.
    with database.transaction() as connection:
        connection.execute("DROP TRIGGER reject_second")
    catalog_medals(str(medals), database)
    assert len(_committed(database, "medals_catalog")) == 2


@pytest.mark.parametrize(("catalog", "table", "source"), [
    (catalog_medals, "medals_catalog", "medals"),
    (catalog_squadrons, "squadrons", "squadrons"),
])
def test_cataloger_waits_for_the_persistence_lock(
    database: DatabaseManager,
    catalog: Callable[[str, DatabaseManager], None],
    table: str,
    source: str,
    request: pytest.FixtureRequest,
) -> None:
    folder = request.getfixturevalue(source)
    done = threading.Event()

    def run() -> None:
        try:
            catalog(str(folder), database)
            done.set()
        finally:
            database.close()

    worker = threading.Thread(target=run)
    with database._lock:
        worker.start()
        assert not done.wait(0.5)
        assert _committed(database, table) == []
    worker.join(timeout=10)
    assert done.is_set()
    assert _committed(database, table)


def test_immediate_transaction_holds_the_write_lock_before_reading(
    database: DatabaseManager,
) -> None:
    other = sqlite3.connect(database.db_path, timeout=0)
    try:
        with database.transaction(immediate=True):
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")
        other.execute("BEGIN IMMEDIATE")
        other.rollback()
    finally:
        other.close()


@pytest.mark.parametrize("module", ["medal_cataloger.py", "squadron_cataloger.py"])
def test_catalogers_open_no_connection_and_use_relative_imports(module: str) -> None:
    tree = ast.parse((PACKAGE / module).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr != "connect"
        elif isinstance(node, ast.ImportFrom):
            assert node.level or (node.module or "").split(".")[0] != "woff"
        elif isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] != "woff" for alias in node.names)
