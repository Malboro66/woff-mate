"""The watchdog in the background of a window, and what tells the window that something was stored."""
from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import replace

from .career_views import CampaignFeed
from .config import WatchdogConfig
from .woff_watchdog import WoFFWatchdog

log = logging.getLogger("WoFFWatch")


class CampaignImport:
    """Runs one watchdog in its own thread. It tries again when the campaign cannot be read yet."""

    def __init__(self, config: WatchdogConfig,
                 watchdog: Callable[[WatchdogConfig], WoFFWatchdog] = WoFFWatchdog,
                 pause: float = 5.0) -> None:
        self.feed = CampaignFeed.READING
        self.database_ready = threading.Event()  # Nothing else may open the database before.
        self._config = config
        self._watchdog = watchdog
        self._pause = pause
        self._current: WoFFWatchdog | None = None
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="campaign-import", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self, timeout: float = 30.0) -> bool:
        """Ask for an orderly end; False when the work in progress outlasts the timeout."""
        self._stopping.set()
        if self._current is not None:
            self._current.request_stop()
        if self._thread.is_alive():
            self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self) -> None:
        config = self._config
        while not self._stopping.is_set():
            try:
                watchdog = self._watchdog(config)
            except Exception as error:  # noqa: BLE001 - thread boundary: the window tells the player
                # Trying again could repeat a failed migration and its backup.
                log.error("Could not open the database: %s", error)
                self.feed = CampaignFeed.FAILED
                self.database_ready.set()
                return
            self._current = watchdog
            self.database_ready.set()
            try:
                if watchdog.start():
                    self.feed = CampaignFeed.WATCHING
                    if self._stopping.is_set():
                        watchdog.request_stop()
                    watchdog.run_forever()  # Closes everything before it returns.
            except Exception as error:  # noqa: BLE001 - thread boundary: the window tells the player
                log.error("Could not read the campaign: %s", error)
            if not self._stopping.is_set():
                self.feed = CampaignFeed.RETRYING
                # The backup of this session was made by the first attempt.
                config = replace(config, backup_export=False)
                self._stopping.wait(self._pause)


class StoredChanges:
    """Whether another connection stored something since the last question."""

    def __init__(self, connect: Callable[[], sqlite3.Connection]) -> None:
        self._connect = connect
        self._connection: sqlite3.Connection | None = None
        self._version: int | None = None

    def seen(self) -> bool:
        """The first answer is always True, because nothing was compared before."""
        try:
            if self._connection is None:
                self._connection = self._connect()
                self._version = None
            version = int(self._connection.execute("PRAGMA data_version").fetchone()[0])
        except (OSError, sqlite3.Error):
            self.close()
            return False
        changed = version != self._version
        self._version = version
        return changed

    def close(self) -> None:
        connection, self._connection = self._connection, None
        if connection is not None:
            connection.close()
