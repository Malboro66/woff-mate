"""Issue #147: source bytes held in memory have an explicit ceiling."""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import tracemalloc
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from .. import squadron_cataloger, woff_watchdog
from ..handler import FileProcessor, WoFFEventHandler
from ..ingestion import snapshot as snapshot_module
from ..ingestion.deferred import DependencyRetryPolicy
from ..ingestion.outcome import ProcessingReason, ProcessingStatus
from ..ingestion.scheduler import EventScheduler
from ..ingestion.snapshot import (
    MAX_SOURCE_BYTES,
    SnapshotFailure,
    SnapshotFailureKind,
    StableSnapshotReader,
    digest_expected_bytes,
)
from ..woff_watchdog import _source_generation
from .test_issue98_squadron_catalog import _catalog, _rows, _scramble, _seed

LIMIT = 4096


@pytest.fixture
def small_limit(monkeypatch: pytest.MonkeyPatch) -> int:
    monkeypatch.setattr(snapshot_module, "MAX_SOURCE_BYTES", LIMIT)
    monkeypatch.setattr(woff_watchdog, "MAX_SOURCE_BYTES", LIMIT)
    return LIMIT


def _sparse(path: Path, size: int) -> Path:
    with open(path, "wb") as target:
        target.truncate(size)
    return path


def _reader(sleeps: list[float] | None = None) -> StableSnapshotReader:
    waits = sleeps if sleeps is not None else []
    return StableSnapshotReader(timeout=3, interval=1, sleep=waits.append)


def test_real_limit_refuses_a_huge_file_without_allocating_it(tmp_path: Path) -> None:
    source = _sparse(tmp_path / "mission.log", MAX_SOURCE_BYTES + 1)
    sleeps: list[float] = []
    tracemalloc.start()
    try:
        with pytest.raises(SnapshotFailure) as caught:
            _reader(sleeps).acquire(str(source))
        generation = _source_generation(str(source))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert caught.value.kind is SnapshotFailureKind.OVERSIZED
    assert caught.value.attempts == 1 and sleeps == []
    assert str(tmp_path) not in str(caught.value)
    assert generation[-1] == "oversized"
    assert peak < 1024 * 1024


def test_batch_refuses_an_oversized_file(tmp_path: Path, small_limit: int) -> None:
    good = tmp_path / "good.txt"
    good.write_bytes(b"x")
    bad = _sparse(tmp_path / "bad.txt", small_limit + 1)
    sleeps: list[float] = []
    with pytest.raises(SnapshotFailure) as caught:
        list(_reader(sleeps).iter_stable([str(good), str(bad)]))
    assert caught.value.kind is SnapshotFailureKind.OVERSIZED
    assert sleeps == []


def test_file_of_exactly_the_limit_is_accepted(tmp_path: Path, small_limit: int) -> None:
    source = tmp_path / "Pilot1Log.txt"
    data = os.urandom(small_limit)
    source.write_bytes(data)
    assert _reader().acquire(str(source)).data == data
    assert [item.data for item in _reader().iter_stable([str(source)])] == [data]
    assert _source_generation(str(source))[-1] != "oversized"


def test_source_that_grows_past_the_limit_is_not_followed(
    tmp_path: Path, small_limit: int
) -> None:
    source = tmp_path / "Pilot1Log.txt"
    source.write_bytes(b"a" * small_limit)

    def grow(_delay: float) -> None:
        _sparse(source, small_limit * 100)

    with pytest.raises(SnapshotFailure) as caught:
        StableSnapshotReader(timeout=3, interval=1, sleep=grow).acquire(str(source))
    assert caught.value.kind is SnapshotFailureKind.OVERSIZED
    assert caught.value.attempts == 2


def test_growth_between_stat_and_read_asks_for_one_extra_byte_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "Pilot1Log.txt"
    source.write_bytes(b"a" * 100)
    real_fstat = os.fstat
    grown = False

    def fstat(descriptor: int) -> os.stat_result:
        nonlocal grown
        result = real_fstat(descriptor)
        if not grown:
            grown = True
            with open(source, "ab") as writer:
                writer.truncate(8 * 1024 * 1024)
        return result

    monkeypatch.setattr(snapshot_module.os, "fstat", fstat)
    reader = _reader()
    tracemalloc.start()
    try:
        with pytest.raises(OSError):
            reader._read_verified(str(source))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert grown and peak < 1024 * 1024


def test_expected_digest_does_not_follow_growth(tmp_path: Path) -> None:
    source = _sparse(tmp_path / "Pilot1Log.txt", 8 * 1024 * 1024)
    tracemalloc.start()
    try:
        digest = digest_expected_bytes(str(source), 100)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert digest == hashlib.sha256(bytes(101)).hexdigest()
    assert peak < 1024 * 1024


def test_unbounded_reads_do_not_return_to_the_admitted_path() -> None:
    # Both generation checks must hash through the bounded helper.
    for function in (_source_generation, WoFFEventHandler._verify_pilot_commit):
        names = function.__code__.co_names
        assert "digest_expected_bytes" in names
        assert "open" not in names


def test_growth_before_open_is_oversized(tmp_path: Path, small_limit: int) -> None:
    source = tmp_path / "Pilot1Log.txt"
    source.write_bytes(b"a" * 10)

    def stat_then_grow(path: str) -> os.stat_result:
        result = os.stat(path)
        _sparse(source, small_limit + 1)
        return result

    reader = StableSnapshotReader(
        timeout=1, interval=1, stat=stat_then_grow, sleep=lambda _: None
    )
    with pytest.raises(SnapshotFailure) as caught:
        reader.acquire(str(source))
    assert caught.value.kind is SnapshotFailureKind.OVERSIZED
    assert caught.value.attempts == 1


def test_oversized_metadata_prevents_any_read(tmp_path: Path, small_limit: int) -> None:
    source = _sparse(tmp_path / "Pilot1Log.txt", small_limit + 1)
    read = MagicMock()
    with pytest.raises(SnapshotFailure):
        StableSnapshotReader(timeout=1, interval=1, read=read).acquire(str(source))
    read.assert_not_called()


def test_oversized_batch_is_refused_before_any_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "Squadrons"
    folder.mkdir()
    (folder / "Esc 15.txt").write_bytes(_scramble("DEADBEEF"))
    monkeypatch.setattr(squadron_cataloger, "_MAX_BATCH_BYTES", 1)
    reader = MagicMock()
    _catalog(folder, tmp_path / "catalog.db", reader=reader)
    reader.iter_stable.assert_not_called()


def test_waiting_between_observations_holds_no_copy(tmp_path: Path) -> None:
    size = 8 * 1024 * 1024
    source = tmp_path / "Pilot1Log.txt"
    source.write_bytes(b"a" * size)
    held: list[int] = []

    def record(_delay: float) -> None:
        held.append(tracemalloc.get_traced_memory()[0])

    tracemalloc.start()
    try:
        snapshot = StableSnapshotReader(timeout=3, interval=1, sleep=record).acquire(
            str(source)
        )
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(snapshot.data) == size
    assert held and max(held) < size // 2
    assert peak < size * 3 // 2


def test_one_accepted_source_always_fits_the_deferred_budget() -> None:
    assert MAX_SOURCE_BYTES <= DependencyRetryPolicy().max_retained_bytes


def test_pipeline_reports_oversize_apart_from_access_failures(
    tmp_path: Path, small_limit: int, caplog: pytest.LogCaptureFixture
) -> None:
    source = _sparse(tmp_path / "campaign.xml", small_limit + 1)
    database, engine = MagicMock(), MagicMock()
    with caplog.at_level(logging.WARNING, logger="WoFFWatch"):
        outcome = FileProcessor(database, engine).process(str(source), "modified")
    assert outcome.status is ProcessingStatus.PERMANENT_REJECTION
    assert outcome.reason is ProcessingReason.SNAPSHOT_REJECTED
    assert outcome.retry_input is None
    assert database.mock_calls == [] and engine.mock_calls == []
    assert "source=campaign.xml state=oversized attempts=1" in caplog.text
    assert str(tmp_path) not in caplog.text


@pytest.mark.parametrize("raced", [False, True])
def test_squadron_batch_total_is_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, raced: bool,
) -> None:
    folder = tmp_path / "Squadrons"
    folder.mkdir()
    database = tmp_path / "catalog.db"
    _seed(database)
    before = _rows(database)
    payload = _scramble("DEADBEEF")
    for name in ("Esc 15.txt", "Esc 16.txt"):
        (folder / name).write_bytes(payload)
    total = 2 * len(payload)
    monkeypatch.setattr(squadron_cataloger, "_MAX_BATCH_BYTES", total - 1)
    if raced:
        # The files were still small when the folder was listed.
        real_lstat = os.lstat

        def lstat(path: str) -> os.stat_result:
            values = list(real_lstat(path))
            values[6] = 1
            return os.stat_result(values)

        monkeypatch.setattr(squadron_cataloger.os, "lstat", lstat)
    with caplog.at_level(logging.WARNING, logger="WoFFWatch"):
        _catalog(folder, database)
    assert "batch rejected: oversized" in caplog.text
    assert _rows(database) == before
    monkeypatch.undo()
    monkeypatch.setattr(squadron_cataloger, "_MAX_BATCH_BYTES", total)
    _catalog(folder, database)
    assert len(_rows(database)) == 2


def test_shutdown_waits_for_a_slow_read_and_then_ends(tmp_path: Path) -> None:
    source = tmp_path / "campaign.xml"
    source.write_bytes(b"<Campaign/>")
    reading, release = threading.Event(), threading.Event()

    def slow_read(path: str) -> bytes:
        reading.set()
        assert release.wait(10)
        return Path(path).read_bytes()

    processor = FileProcessor(MagicMock(), MagicMock())
    processor.guard = StableSnapshotReader(  # type: ignore[assignment]
        timeout=1, interval=1, read=slow_read, sleep=lambda _: None
    )
    scheduler = EventScheduler(
        processor.process, max_workers=1, max_pending_events=2,
        sqlite_capability="no-sqlite",
    )
    assert scheduler.submit(str(source), "modified")
    assert reading.wait(10)
    stopping = threading.Thread(target=scheduler.shutdown)
    stopping.start()
    stopping.join(0.1)
    assert stopping.is_alive()
    assert not scheduler.submit(str(tmp_path / "later.xml"), "modified")
    release.set()
    stopping.join(10)
    assert not stopping.is_alive()
