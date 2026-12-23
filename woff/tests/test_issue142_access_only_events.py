"""Issue #142: reading a source must not look like a campaign change.

Windows refreshes a stale last-access time when a file is read, and the Observer
reports that as ``modified``. Startup reads every pilot source itself, so such a
callback is an echo of its own work. All campaign data here is synthetic.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from .. import woff_watchdog
from ..config import WatchdogConfig
from ..handler import WoFFEventHandler
from .test_issue142_live_recovery import _dossier, _published


@pytest.fixture
def campaign(tmp_path: Path):
    root = tmp_path / "campaign"
    root.mkdir()
    source = root / "Pilot1Dossier.txt"
    source.write_bytes(_dossier("Alpha", 1))
    config = WatchdogConfig(
        watch_paths=[str(root)],
        export_path=str(tmp_path / "export" / "db.sqlite"),
        watched_extensions=[".txt"],
        stability_timeout_sec=0.5,
        stability_check_interval_sec=0.001,
    )
    return source, config


def _start_with(config: WatchdogConfig, action):
    """Start with a silent Observer, running ``action`` before the first phase."""
    real_submit = woff_watchdog.WoFFWatchdog._submit_source_phases

    def submit(watchdog, sources):
        action(watchdog._handler)
        return real_submit(watchdog, sources)

    with patch.object(woff_watchdog, "Observer"), patch.object(
        woff_watchdog.WoFFWatchdog, "_submit_source_phases", submit
    ):
        watchdog = woff_watchdog.WoFFWatchdog(config)
        assert watchdog.start()
        return watchdog


def test_unchanged_source_event_does_not_abort_startup(campaign):
    source, config = campaign
    watchdog = _start_with(
        config, lambda handler: handler._handle(str(source), "modified")
    )
    try:
        assert watchdog.reconciliation_complete
        assert _published(watchdog) == ("Alpha", 1)
    finally:
        watchdog.stop()


def _rewrite(source: Path) -> None:
    source.write_bytes(_dossier("Alpha", 22))


def _rewrite_with_same_size_and_times(source: Path) -> None:
    before = source.stat()
    content = _dossier("Alpha", 2)
    assert len(content) == before.st_size
    source.write_bytes(content)
    os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert source.stat().st_mtime_ns == before.st_mtime_ns


@pytest.mark.parametrize("change", [_rewrite, _rewrite_with_same_size_and_times])
def test_changed_source_event_still_aborts_startup(campaign, change):
    """The event alone must reject: restoring the bytes later proves nothing."""
    source, config = campaign
    original = source.read_bytes()
    times = source.stat()

    def action(handler):
        change(source)
        handler._handle(str(source), "modified")
        source.write_bytes(original)
        os.utime(source, ns=(times.st_atime_ns, times.st_mtime_ns))

    with pytest.raises(RuntimeError, match="startup recursive inventory changed"):
        _start_with(config, action)


@pytest.mark.parametrize("event", ["created", "moved", "deleted", "moved-away"])
def test_only_modified_events_can_be_access_echoes(campaign, event):
    source, config = campaign
    with pytest.raises(RuntimeError, match="startup recursive inventory changed"):
        _start_with(config, lambda handler: handler._handle(str(source), event))


def test_unknown_source_event_still_aborts_startup(campaign):
    source, config = campaign
    unknown = str(source.with_name("Pilot2Dossier.txt"))
    with pytest.raises(RuntimeError, match="startup recursive inventory changed"):
        _start_with(config, lambda handler: handler._handle(unknown, "modified"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows last-access semantics")
def test_real_observer_starts_with_stale_access_times(campaign):
    """NTFS refreshes last-access on read only when it is over an hour old."""
    source, config = campaign
    stale = time.time() - 2 * 24 * 3600
    os.utime(source, (stale, stale))
    watchdog = woff_watchdog.WoFFWatchdog(config)
    assert watchdog.start()
    try:
        assert watchdog.reconciliation_complete
        assert _published(watchdog) == ("Alpha", 1)
    finally:
        watchdog.stop()


def test_intermediate_generation_cannot_be_published_by_startup(campaign):
    """A -> B -> A with a late callback: B must not be committed as verified."""
    source, config = campaign
    original, times = source.read_bytes(), source.stat()
    real_wait = woff_watchdog.WoFFWatchdog._wait_startup_observer_idle
    restored = []

    def restore_then_notify(watchdog):
        if not restored:
            restored.append(None)
            source.write_bytes(original)
            os.utime(source, ns=(times.st_atime_ns, times.st_mtime_ns))
            watchdog._handler._handle(str(source), "modified")
        return real_wait(watchdog)

    with patch.object(
        woff_watchdog.WoFFWatchdog, "_wait_startup_observer_idle", restore_then_notify
    ), pytest.raises(RuntimeError, match="startup recursive inventory changed"):
        _start_with(config, lambda _handler: _rewrite(source))
    assert restored
    connection = sqlite3.connect(config.export_path)
    try:
        assert connection.execute("SELECT COUNT(*) FROM pilots").fetchone() == (0,)
    finally:
        connection.close()


def _pilot_log(missions: int) -> bytes:
    rows = [
        ";".join([
            f"{day}/", "4/", "1917", "10h", "30", "Flanders", "Base", "Patrol",
            "SE.5a", "", "45", "100", "SE5a", "A Squadron", "troops", "Target",
            "N50", "E2", "", "Final Status: Mission completed.",
        ])
        for day in range(1, missions + 1)
    ]
    return ("\n".join([str(missions), *rows]) + "\n").encode("cp1252")


@pytest.mark.parametrize("case", ["dossier-truncated", "log-empty", "log-cut", "dossier-swapped"])
def test_restored_source_is_reread_after_startup(campaign, case):
    """Whatever startup made of a transient B, the bytes on disk must win.

    POSIX change times expose the restore itself, so startup refuses it there.
    Windows has no such evidence and must reread the source instead.
    """
    source, config = campaign
    log_path = source.with_name("Pilot1Log.txt")
    log_path.write_bytes(_pilot_log(1))
    changed = source if case.startswith("dossier") else log_path
    original, times = changed.read_bytes(), changed.stat()
    transient = {
        "dossier-truncated": original[: len(original) // 3],
        "log-empty": b"0\n",
        "log-cut": original[:40],
        "dossier-swapped": _dossier("Alpha", 22),
    }[case]
    real_submit = WoFFEventHandler.submit_initial
    real_wait = woff_watchdog.WoFFWatchdog._wait_startup_observer_idle
    done = []

    def submit(handler, path):
        # The swapped Dossier only disappears under the already imported Log phase.
        first = "Pilot1Log.txt" if case == "dossier-swapped" else changed.name
        if Path(path).name == first and not done:
            changed.write_bytes(transient)
        return real_submit(handler, path)

    def restore_then_notify(watchdog):
        if not done:
            done.append(None)
            changed.write_bytes(original)
            os.utime(changed, ns=(times.st_atime_ns, times.st_mtime_ns))
            watchdog._handler._handle(str(changed), "modified")
        return real_wait(watchdog)

    with patch.object(woff_watchdog, "Observer"), patch.object(
        WoFFEventHandler, "submit_initial", submit
    ), patch.object(
        woff_watchdog.WoFFWatchdog, "_wait_startup_observer_idle", restore_then_notify
    ):
        watchdog = woff_watchdog.WoFFWatchdog(config)
        if sys.platform != "win32":
            with pytest.raises(RuntimeError, match="startup recursive inventory changed"):
                watchdog.start()
            assert done
            return
        assert watchdog.start()
    try:
        assert done
        assert watchdog._handler is not None
        scheduler = watchdog._handler.scheduler
        assert scheduler.wait_for_paths([str(changed)], 5)
        assert scheduler.wait_for_paths([str(log_path)], 5)
        assert watchdog.reconciliation_complete
        assert _published(watchdog) == ("Alpha", 1)
        assert watchdog.db_manager._get_conn().execute(
            "SELECT COUNT(*) FROM missions"
        ).fetchone() == (1,)
    finally:
        watchdog.stop()
