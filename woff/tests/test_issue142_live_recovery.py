"""Issue #142: the inventory guard must not disable ordinary live ingestion.

The simulator rewrites one Dossier many times per session. A source that merely
changed is not an ambiguous source, and a resolved ambiguity must not require a
process restart. All campaign data here is synthetic.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import woff_watchdog
from ..config import WatchdogConfig
from ..ingestion.outcome import ProcessingReason, ProcessingStatus
from .dossier_support import verified_dossier_lines
from .test_dossier_parser import _encode_dossier


def _dossier(name: str, missions: int, rank: str = "Captain", slot: int = 1) -> bytes:
    fields = {
        3: rank, 4: name, 5: "Synthetic", 11: "60", 16: "1", 17: "1",
        41: "50", 46: str(missions), 52: "10", 83: "A Squadron",
        84: "SE.5a", 88: "Filescamp", 89: "Arras",
    }
    return _encode_dossier(verified_dossier_lines(fields), f"Pilot{slot}Dossier.txt")


@pytest.fixture
def running(tmp_path: Path):
    """A successfully started watchdog whose events the test delivers itself."""
    root = tmp_path / "campaign"
    source = root / "Pilot1Dossier.txt"
    root.mkdir()
    source.write_bytes(_dossier("Alpha", 1))
    config = WatchdogConfig(
        watch_paths=[str(root)],
        export_path=str(tmp_path / "export" / "db.sqlite"),
        watched_extensions=[".txt"],
        stability_timeout_sec=0.1,
        stability_check_interval_sec=0.001,
    )
    with patch.object(woff_watchdog, "Observer"):
        watchdog = woff_watchdog.WoFFWatchdog(config)
        assert watchdog.start()
        assert watchdog.reconciliation_complete
        yield root, source, watchdog
        watchdog.stop()


def _published(watchdog, slot: int = 1):
    return watchdog.db_manager._get_conn().execute(
        "SELECT p.fName, p.missions FROM pilot_slot_bindings b "
        "JOIN pilots p ON p.id = b.pilotId WHERE b.slot = ?", (slot,)
    ).fetchone()


def _deliver(watchdog, path: Path, event: str = "modified") -> bool:
    accepted = watchdog._handler._handle(str(path), event)
    assert watchdog._handler.scheduler.wait_for_paths([str(path)], 5)
    return accepted


def _during_import(watchdog, action, times: int = 1):
    """Run ``action`` between snapshot verification and the final guard."""
    engine = watchdog.campaign_engine
    real_import = engine.process_dossier_import
    calls = []

    def importing(*args, **kwargs):
        if len(calls) < times:
            calls.append(None)
            action(len(calls))
        return real_import(*args, **kwargs)

    return patch.object(engine, "process_dossier_import", side_effect=importing)


def test_source_rewritten_during_import_converges_without_an_extra_event(running):
    root, source, watchdog = running
    source.write_bytes(_dossier("Alpha", 2))
    with _during_import(
        watchdog, lambda _call: source.write_bytes(_dossier("Alpha", 33))
    ):
        _deliver(watchdog, source)
    assert _published(watchdog) == ("Alpha", 33)
    assert watchdog.reconciliation_complete

    source.write_bytes(_dossier("Alpha", 44))
    assert _deliver(watchdog, source)
    assert _published(watchdog) == ("Alpha", 44)


def test_unrelated_directory_change_during_scan_is_not_ambiguity(running):
    root, source, watchdog = running
    source.write_bytes(_dossier("Alpha", 5))
    real_scan = woff_watchdog._scan_startup_sources
    calls = []

    def scan(path):
        calls.append(path)
        if len(calls) == 1:
            real_scandir = os.scandir

            def changing(directory):
                (root / "unrelated.tmp").write_bytes(b"synthetic")
                stamp = root.stat().st_mtime_ns + 5_000_000_000
                os.utime(root, ns=(stamp, stamp))
                return real_scandir(directory)

            with patch.object(woff_watchdog.os, "scandir", side_effect=changing):
                return real_scan(path)
        return real_scan(path)

    # Admission uses its own scan; this exercises the worker's commit guard.
    with patch.object(woff_watchdog, "_scan_startup_sources", side_effect=scan):
        outcome = watchdog._handler.processor.process(str(source), "modified")
    assert len(calls) > 1
    assert outcome.status is ProcessingStatus.SUCCESS
    assert _published(watchdog) == ("Alpha", 5)
    assert watchdog.reconciliation_complete


def test_source_absent_when_callback_arrives_does_not_revoke_inventory(running):
    """Replace-by-rename can deliver an event while the name is briefly absent."""
    root, source, watchdog = running
    source.unlink()
    _deliver(watchdog, source)
    assert watchdog.reconciliation_complete
    source.write_bytes(_dossier("Alpha", 6))
    assert _deliver(watchdog, source, "created")
    assert _published(watchdog) == ("Alpha", 6)


def test_resolved_duplicate_recovers_latest_source_without_restart(running):
    root, source, watchdog = running
    duplicate = root / "backup" / source.name
    duplicate.parent.mkdir()
    duplicate.write_bytes(_dossier("Gamma", 9))
    assert _deliver(watchdog, duplicate, "created") is False
    source.write_bytes(_dossier("Alpha", 7))
    assert _deliver(watchdog, source) is False

    # An unresolved ambiguity stays closed, however often recovery runs.
    for _ in range(3):
        assert watchdog.recover_reconciliation() is False
    assert not watchdog.reconciliation_complete
    assert _published(watchdog) == ("Alpha", 1)

    duplicate.unlink()
    assert watchdog.recover_reconciliation() is True
    assert watchdog.reconciliation_complete
    assert _published(watchdog) == ("Alpha", 7)
    source.write_bytes(_dossier("Alpha", 8))
    assert _deliver(watchdog, source)
    assert _published(watchdog) == ("Alpha", 8)


def test_recovery_reconciles_vacancy_dropped_while_incomplete(running):
    root, source, watchdog = running
    second = root / "Pilot2Dossier.txt"
    second.write_bytes(_dossier("Bravo", 3, slot=2))
    assert _deliver(watchdog, second, "created")
    duplicate = root / "backup" / source.name
    duplicate.parent.mkdir()
    duplicate.write_bytes(_dossier("Gamma", 9))
    assert _deliver(watchdog, duplicate, "created") is False
    second.unlink()
    _deliver(watchdog, second, "deleted")
    duplicate.unlink()
    assert watchdog.recover_reconciliation() is True
    assert _published(watchdog, 2) is None
    assert _published(watchdog) == ("Alpha", 1)


def test_duplicate_during_recovery_keeps_inventory_incomplete(running):
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    duplicate = root / "backup" / source.name
    duplicate.parent.mkdir()
    source.write_bytes(_dossier("Alpha", 12))
    with _during_import(
        watchdog, lambda _call: duplicate.write_bytes(_dossier("Gamma", 9))
    ):
        assert watchdog.recover_reconciliation() is False
    assert not watchdog.reconciliation_complete
    assert _published(watchdog) == ("Alpha", 1)


def test_source_that_never_settles_is_bounded_then_recovers(running):
    root, source, watchdog = running
    source.write_bytes(_dossier("Alpha", 100))
    with _during_import(
        watchdog,
        lambda call: source.write_bytes(_dossier("Alpha", 100 + call)),
        times=50,
    ) as importing:
        _deliver(watchdog, source)
        assert importing.call_count < 10
    assert _published(watchdog) == ("Alpha", 1)
    assert not watchdog.reconciliation_complete
    assert watchdog.recover_reconciliation() is True
    assert _published(watchdog)[1] > 100


def test_run_loop_attempts_recovery(running):
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    source.write_bytes(_dossier("Alpha", 21))
    waits = []

    def tick(_seconds):
        waits.append(None)
        if len(waits) == 2:
            watchdog._stop_event.set()

    with patch.object(watchdog._stop_event, "wait", side_effect=tick), patch.object(
        watchdog, "stop"
    ):
        watchdog.run_forever()
    assert _published(watchdog) == ("Alpha", 21)
    assert watchdog.reconciliation_complete


def test_database_error_during_recovery_is_retried_by_the_run_loop(running, caplog):
    """A busy database must delay recovery, not stop the monitoring."""
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    source.write_bytes(_dossier("Alpha", 21))
    real_bindings = watchdog.db_manager.list_slot_bindings
    attempts, waits, states = [], [], []

    def busy_once(namespace):
        attempts.append(None)
        if len(attempts) == 1:
            raise sqlite3.OperationalError("database is locked")
        return real_bindings(namespace)

    def tick(_seconds):
        waits.append(None)
        states.append(watchdog.reconciliation_complete)
        if len(waits) == 3:
            watchdog._stop_event.set()

    with patch.object(
        watchdog.db_manager, "list_slot_bindings", side_effect=busy_once
    ), patch.object(watchdog._stop_event, "wait", side_effect=tick), patch.object(
        watchdog, "stop"
    ):
        watchdog.run_forever()
    assert states == [False, False, True]
    assert _published(watchdog) == ("Alpha", 21)
    assert "category=recovery-database-error" in caplog.text


def _busy(times: int):
    """Raise a transient SQLite error on the first ``times`` calls."""
    calls: list[None] = []

    def check(*_args):
        calls.append(None)
        if len(calls) <= times:
            raise sqlite3.OperationalError("database is locked")

    return check


def test_import_that_cannot_be_stored_keeps_recovery_open(running, caplog):
    """The bounded retries can all fail; that must not look like a recovery."""
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    source.write_bytes(_dossier("Alpha", 21))
    attempts = watchdog._handler.scheduler.persistence_retry_policy.max_attempts
    with _during_import(watchdog, _busy(attempts), times=attempts):
        assert watchdog.recover_reconciliation() is False
        assert not watchdog.reconciliation_complete
        assert _published(watchdog) == ("Alpha", 1)
        assert "category=recovery-not-persisted" in caplog.text
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 21)


def test_vacancy_that_cannot_be_stored_keeps_recovery_open(running):
    root, source, watchdog = running
    second = root / "Pilot2Dossier.txt"
    second.write_bytes(_dossier("Bravo", 3, slot=2))
    assert _deliver(watchdog, second, "created")
    watchdog._handler._invalidate_live_inventory("synthetic")
    second.unlink()
    processor = watchdog._handler.processor
    busy = _busy(processor.vacancy_retry_policy.max_attempts)
    real_release = watchdog.db_manager.release_slot_binding

    def release(binding):
        busy()
        return real_release(binding)

    with patch.object(watchdog.db_manager, "release_slot_binding", release):
        assert watchdog.recover_reconciliation() is False
        assert _published(watchdog, 2) == ("Bravo", 3)
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog, 2) is None


def test_unsaved_vacancy_is_not_hidden_by_an_orphan_dependent(running):
    """A remaining Log takes over the retained proof inside the scheduler."""
    root, source, watchdog = running
    second = root / "Pilot2Dossier.txt"
    second.write_bytes(_dossier("Bravo", 3, slot=2))
    assert _deliver(watchdog, second, "created")
    watchdog._handler._invalidate_live_inventory("synthetic")
    second.unlink()
    (root / "Pilot2Log.txt").write_bytes(b"0\n")
    processor = watchdog._handler.processor
    real_release = watchdog.db_manager.release_slot_binding
    locked = [True]

    def release(binding):
        if locked:
            raise sqlite3.OperationalError("database is locked")
        return real_release(binding)

    with patch.object(processor, "_retry_sleep"), patch.object(
        watchdog.db_manager, "release_slot_binding", release
    ):
        assert watchdog.recover_reconciliation() is False
        assert watchdog.recover_reconciliation() is False
        assert _published(watchdog, 2) == ("Bravo", 3)
        locked.clear()
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog, 2) is None


@pytest.mark.parametrize(
    "error",
    [
        sqlite3.OperationalError("database or disk is full"),
        sqlite3.OperationalError("attempt to write a readonly database"),
        sqlite3.DatabaseError("database disk image is malformed"),
    ],
)
def test_unavailable_database_keeps_recovery_open(running, error):
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    source.write_bytes(_dossier("Alpha", 21))

    def fail(_call):
        raise error

    with _during_import(watchdog, fail):
        assert watchdog.recover_reconciliation() is False
        assert _published(watchdog) == ("Alpha", 1)
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 21)


def test_read_error_inside_the_worker_keeps_recovery_open(running):
    root, source, watchdog = running
    watchdog._handler._invalidate_live_inventory("synthetic")
    source.write_bytes(_dossier("Alpha", 21))
    busy = _busy(1)
    real_epoch = watchdog.db_manager.get_slot_epoch

    def epoch(*key):
        busy()
        return real_epoch(*key)

    with patch.object(watchdog.db_manager, "get_slot_epoch", epoch):
        assert watchdog.recover_reconciliation() is False
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 21)


def test_rejected_content_does_not_keep_recovery_open(running):
    """Repeating it could never succeed, and other pilots must resume."""
    root, source, watchdog = running
    second = root / "Pilot2Dossier.txt"
    second.write_bytes(b"synthetic invalid content")
    source.write_bytes(_dossier("Alpha", 21))
    watchdog._handler._invalidate_live_inventory("synthetic")

    def constraint(_call):
        raise sqlite3.IntegrityError("CHECK constraint failed: synthetic")

    with _during_import(watchdog, constraint):
        assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 1)
    source.write_bytes(_dossier("Alpha", 22))
    assert _deliver(watchdog, source)
    assert _published(watchdog) == ("Alpha", 22)


def test_database_error_in_directory_callback_does_not_escape(running):
    """The Observer thread must survive and later converge."""
    root, source, watchdog = running
    source.write_bytes(_dossier("Alpha", 30))
    with patch.object(
        watchdog.db_manager,
        "list_slot_bindings",
        side_effect=sqlite3.OperationalError("database is locked"),
    ):
        watchdog._handler._reconcile_directory(str(root / "backup"), "deleted")
    assert not watchdog.reconciliation_complete
    assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 30)


def test_duplicate_found_while_replaying_startup_notifications_recovers(running):
    """Startup may finish incomplete, but the run loop must then converge."""
    root, source, watchdog = running
    handler = watchdog._handler
    duplicate = root / "backup" / source.name
    duplicate.parent.mkdir()
    duplicate.write_bytes(_dossier("Gamma", 9))
    source.write_bytes(_dossier("Alpha", 7))
    handler._startup_echoes[str(source)] = None
    handler.finish_startup_inventory()
    assert not watchdog.reconciliation_complete
    assert watchdog.recover_reconciliation() is False
    duplicate.unlink()
    assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 7)


def test_domain_rejection_keeps_its_typed_reason(running, caplog):
    """A rank change without any game date is rejected, not an internal error."""
    root, source, watchdog = running
    source.write_bytes(_dossier("Alpha", 1, rank="Lieutenant"))
    outcome = watchdog._handler.processor.process(str(source), "modified")
    assert outcome.reason is ProcessingReason.PERSISTENCE_REJECTED
    assert not [r for r in caplog.records if r.exc_info]
    assert watchdog.reconciliation_complete


def test_duplicate_created_after_final_proof_serializes_after_commit(running):
    """Accepted residual boundary: COMMIT precedes the late external file.

    No filesystem lock covers SQLite. The published row must still be exactly
    the uniquely verified source, the late duplicate must revoke completeness,
    and it must never become the binding.
    """
    root, source, watchdog = running
    handler = watchdog._handler
    source.write_bytes(_dossier("Alpha", 2))
    duplicate = root / "late" / source.name
    real_fence = handler.processor._source_commit_fence
    injected = []

    @contextmanager
    def fence(*args, **kwargs):
        with real_fence(*args, **kwargs):
            duplicate.parent.mkdir()
            duplicate.write_bytes(_dossier("Gamma", 9))
            injected.append(None)
            yield

    with patch.object(handler.processor, "_source_commit_fence", fence):
        outcome = handler.processor.process(str(source), "modified")
    assert injected == [None]
    assert outcome.status is ProcessingStatus.SUCCESS
    assert _published(watchdog) == ("Alpha", 2)

    assert _deliver(watchdog, duplicate, "created") is False
    assert not watchdog.reconciliation_complete
    assert _published(watchdog) == ("Alpha", 2)
    duplicate.unlink()
    assert watchdog.recover_reconciliation() is True
    assert _published(watchdog) == ("Alpha", 2)
