"""Synthetic regression coverage for Issue #98 catalog-generation preservation."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..ingestion.snapshot import (
    SnapshotFailure,
    SnapshotFailureKind,
    StableSnapshotReader,
)
from ..squadron_cataloger import catalog_squadrons


def _scramble(payload_hex: str) -> bytes:
    """Encode synthetic bytes with the separator class observed in real files."""
    return b"".join(
        b"%X%c" % (value, 0x80 + index % 0x80)
        for index, value in enumerate(bytes.fromhex(payload_hex))
    )


def _seed(db: Path, squad: str = "Esc 15", raw: str = "DEADBEEF") -> None:
    DatabaseManager(str(db)).close()
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO squadrons VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET raw_data=excluded.raw_data",
            (squad, squad, bytes.fromhex(raw), squad + ".txt"),
        )


def _rows(db: Path) -> list[tuple[str, str, str]]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "SELECT id, raw_data, source_file FROM squadrons ORDER BY id"
        ).fetchall()
    return [
        (squad, raw.hex().upper() if isinstance(raw, bytes) else raw, source)
        for squad, raw, source in rows
    ]


def _reader(*, read=None) -> StableSnapshotReader:
    return StableSnapshotReader(
        timeout=0.001,
        interval=0.001,
        sleep=lambda _duration: None,
        read=read,
    )


def _catalog(scratchpad: Path, db: Path, *, reader=None) -> None:
    manager = DatabaseManager(str(db))
    try:
        catalog_squadrons(str(scratchpad), manager, reader=reader or _reader())
    finally:
        manager.close()


@pytest.fixture
def sample(tmp_path):
    scratchpad = tmp_path / "Scratchpad"
    scratchpad.mkdir()
    database = tmp_path / "catalog.db"
    _seed(database)
    return scratchpad, database


@pytest.mark.parametrize(
    ("encoded", "diagnostic"),
    [
        (b"", "empty"),
        (b"\r\n", "empty"),
        (b"41\x80", "truncated"),
        (b"41\x8042\x8143\x8244\x8345", "truncated"),
        (b"41\x8042\x8143\x8244\x834\r\n", "truncated"),
        (b"41|42|43|44|", "unsupported"),
        (b"41\x8042\x8143\x8244|", "unsupported"),
        (b"41\x8042\x81\x8243\x8344\x84", "unsupported"),
        (b"\x8041\x8142\x8243\x8344\x84", "unsupported"),
        (b"\x80\x81\x82\x83", "unsupported"),
        (b"41\x80042\x8143\x8244\x83", "unsupported"),
        (b"41\x80100\x8143\x8244\x83", "unsupported"),
        (b"de\x80ad\x81be\x82ef\x83", "unsupported"),
        (b"41 \x8042\x8143\x8244\x83", "unsupported"),
    ],
)
def test_invalid_generation_never_overwrites_last_known_good(
    sample, encoded: bytes, diagnostic: str, caplog
):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(encoded)
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert diagnostic in caplog.text
    assert str(folder) not in caplog.text
    assert "DEADBEEF" not in caplog.text


@pytest.mark.parametrize("failure_kind", [SnapshotFailureKind.CHANGED, SnapshotFailureKind.INACCESSIBLE])
def test_snapshot_failure_preserves_existing_data(sample, failure_kind, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("4142"))

    class FailingReader:
        def iter_stable(self, _paths):
            raise SnapshotFailure(failure_kind, 2)

    with caplog.at_level(logging.WARNING):
        _catalog(folder, db, reader=FailingReader())
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "snapshot-" + failure_kind.value in caplog.text


def test_same_size_mutation_during_observation_does_not_commit(sample):
    folder, db = sample
    source = folder / "Esc 15.txt"
    source.write_bytes(_scramble("4142"))

    def mutate_during_read(path: str) -> bytes:
        observed = Path(path).read_bytes()
        changed = _scramble("4344") if observed == _scramble("4142") else _scramble("4142")
        Path(path).write_bytes(changed)
        before = os.stat(path)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
        return observed

    _catalog(folder, db, reader=_reader(read=mutate_during_read))
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]


def test_truncate_during_observation_does_not_commit(sample):
    folder, db = sample
    source = folder / "Esc 15.txt"
    source.write_bytes(_scramble("4142"))

    def truncate_during_read(path: str) -> bytes:
        observed = Path(path).read_bytes()
        Path(path).write_bytes(observed[:-1])
        return observed

    _catalog(folder, db, reader=_reader(read=truncate_during_read))
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]


def test_stable_generation_upserts_and_replay_does_not_rewrite_row(sample):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "41424344", "Esc 15.txt")]
    with sqlite3.connect(db) as conn:
        first_rowid = conn.execute("SELECT rowid FROM squadrons").fetchone()[0]
        conn.execute("CREATE TABLE audit (counter INTEGER NOT NULL)")
        conn.execute("INSERT INTO audit VALUES (0)")
        conn.execute(
            "CREATE TRIGGER squadron_update AFTER UPDATE ON squadrons "
            "BEGIN UPDATE audit SET counter=counter+1; END"
        )
    # A new modification time makes the cataloger read the same bytes again.
    os.utime(folder / "Esc 15.txt", (1, 1))
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "41424344", "Esc 15.txt")]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT rowid FROM squadrons").fetchone()[0] == first_rowid
        assert conn.execute("SELECT counter FROM audit").fetchone() == (0,)


def test_stable_shorter_generation_cannot_replace_retained_payload(sample, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("4142"))
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "shorter-than-stored" in caplog.text
    assert str(folder) not in caplog.text
    assert "DEADBEEF" not in caplog.text


def test_shorter_generation_aborts_entire_batch_before_writes(sample, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("4142"))
    (folder / "Esc 16.txt").write_bytes(_scramble("43444546"))
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert caplog.text.count("batch rejected") == 1
    assert "shorter-than-stored" in caplog.text


def test_later_shorter_member_rejects_earlier_valid_member(sample, caplog):
    folder, db = sample
    _seed(db, squad="Esc 16")
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    (folder / "Esc 16.txt").write_bytes(_scramble("4546"))
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [
        ("Esc 15", "DEADBEEF", "Esc 15.txt"),
        ("Esc 16", "DEADBEEF", "Esc 16.txt"),
    ]
    assert caplog.text.count("batch rejected") == 1
    assert "shorter-than-stored" in caplog.text


def test_unknown_existing_storage_type_is_preserved(sample, caplog):
    folder, db = sample
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE squadrons SET raw_data = ?", ("DEAD",))
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEAD", "Esc 15.txt")]
    assert "unsupported-stored" in caplog.text


def test_equal_or_larger_stable_generation_can_replace_retained_payload(sample):
    folder, db = sample
    source = folder / "Esc 15.txt"
    source.write_bytes(_scramble("41424344"))
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "41424344", "Esc 15.txt")]
    source.write_bytes(_scramble("4142434445"))
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "4142434445", "Esc 15.txt")]


def test_batch_invalid_member_aborts_all_replacements(sample, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("4142"))
    (folder / "Esc 16.txt").write_bytes(b"")
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert caplog.text.count("batch rejected") == 1


def test_batch_sql_failure_rolls_back_all_changes(sample, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    (folder / "Esc 16.txt").write_bytes(_scramble("4344"))
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TRIGGER reject_second BEFORE INSERT ON squadrons "
            "WHEN NEW.id = 'Esc 16' "
            "BEGIN SELECT RAISE(ABORT, 'artificial regression failure'); END"
        )
    with caplog.at_level(logging.ERROR):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "sqlite-write" in caplog.text
    assert "artificial regression failure" not in caplog.text


def test_empty_directory_is_not_a_delete_signal(sample):
    folder, db = sample
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]


def test_multiple_valid_members_commit_as_one_batch(sample):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    (folder / "Esc 16.txt").write_bytes(_scramble("4344"))
    _catalog(folder, db)
    assert _rows(db) == [
        ("Esc 15", "41424344", "Esc 15.txt"),
        ("Esc 16", "4344", "Esc 16.txt"),
    ]


def test_non_regular_source_rejects_whole_batch(sample, monkeypatch, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("4142"))
    (folder / "Esc 16.txt").mkdir()
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "unsupported-file" in caplog.text


def test_observed_encoded_shape_is_admitted(sample):
    folder, db = sample
    # One- and two-digit tokens, both ends of the separator class, and line
    # breaks between tokens, inside a token and after the last separator.
    (folder / "Esc 15.txt").write_bytes(b"0\x80A\xff\r\n4\r\n1\x9cFF\xc3\r\n")
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "000A41FF", "Esc 15.txt")]


def test_first_seen_malformed_generation_is_not_inserted(sample, caplog):
    folder, db = sample
    (folder / "Esc 16.txt").write_bytes(b"41|42|")
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "unsupported" in caplog.text


def test_malformed_member_rejects_whole_batch(sample, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    (folder / "Esc 16.txt").write_bytes(_scramble("4142434445")[:-1])
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert caplog.text.count("batch rejected") == 1
    assert "truncated" in caplog.text


def test_observation_wait_does_not_grow_with_file_count(tmp_path):
    folder = tmp_path / "Scratchpad"
    folder.mkdir()
    for number in range(40):
        (folder / f"Esc {number}.txt").write_bytes(_scramble("41424344"))
    waits: list[float] = []
    database = tmp_path / "catalog.db"
    _catalog(folder, database, reader=StableSnapshotReader(sleep=waits.append))
    assert waits == [0.15]
    assert len(_rows(database)) == 40


def test_late_settling_member_is_retried_without_losing_the_batch(sample):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    late = folder / "Esc 16.txt"
    late.write_bytes(_scramble("4142"))
    waits: list[float] = []

    def finish_writing(duration: float) -> None:
        if not waits:
            late.write_bytes(_scramble("414243"))
        waits.append(duration)

    _catalog(folder, db, reader=StableSnapshotReader(sleep=finish_writing))
    assert _rows(db) == [
        ("Esc 15", "41424344", "Esc 15.txt"),
        ("Esc 16", "414243", "Esc 16.txt"),
    ]
    assert len(waits) == 2


def test_concurrent_writer_cannot_invalidate_the_batch(sample, monkeypatch):
    folder, db = sample
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE other (value INTEGER)")
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    (folder / "Esc 16.txt").write_bytes(_scramble("43444546"))
    real_connect = sqlite3.connect
    attempts: list[str] = []

    def write_during_preflight(statement: str) -> None:
        if not statement.startswith("SELECT raw_data"):
            return
        other = real_connect(db, timeout=0)
        try:
            other.execute("INSERT INTO other VALUES (1)")
            other.commit()
            attempts.append("written")
        except sqlite3.OperationalError:
            attempts.append("blocked")
        finally:
            other.close()

    def traced_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.set_trace_callback(write_during_preflight)
        return conn

    monkeypatch.setattr("woff.database.sqlite3.connect", traced_connect)
    _catalog(folder, db)
    monkeypatch.undo()
    assert attempts == ["blocked", "blocked"]
    assert [row[1] for row in _rows(db)] == ["41424344", "43444546"]


def test_unencodable_name_rejects_batch_without_escaping(sample, monkeypatch, caplog):
    folder, db = sample
    (folder / "Esc 15.txt").write_bytes(_scramble("41424344"))
    monkeypatch.setattr(
        "woff.squadron_cataloger.os.listdir",
        lambda _path: ["Esc 15.txt", "Esc\udcff.txt"],
    )
    with caplog.at_level(logging.WARNING):
        _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "DEADBEEF", "Esc 15.txt")]
    assert "unsupported-name" in caplog.text


def test_well_formed_prefix_is_a_documented_detection_limit(sample):
    """A cut exactly after a separator is lexically valid and still admitted."""
    folder, db = sample
    complete = _scramble("414243444546")
    (folder / "Esc 15.txt").write_bytes(complete[: len(_scramble("4142434445"))])
    _catalog(folder, db)
    assert _rows(db) == [("Esc 15", "4142434445", "Esc 15.txt")]
