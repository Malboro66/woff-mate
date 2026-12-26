"""The watchdog in the background of a window, and what tells the window that something was stored."""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import replace
from functools import partial

from .career_views import CampaignFeed
from .config import InvalidConfigurationError, WatchdogConfig
from .squadron_history import SquadronHistory, find_campaign_data
from .woff_watchdog import WoFFWatchdog

log = logging.getLogger("WoFFWatch")
_INCOMPLETE_LIMIT = 10  # Checks, one per second. A shorter pause is part of normal writing.


class CampaignImport:
    """Runs one watchdog in its own thread. It tries again when the campaign cannot be read yet."""

    def __init__(self, config: WatchdogConfig,
                 watchdog: Callable[[WatchdogConfig], WoFFWatchdog] = WoFFWatchdog,
                 pause: float = 5.0) -> None:
        self.feed = CampaignFeed.READING
        self.database_ready = threading.Event()  # Nothing else may open the database before.
        self._config = config
        # The first database opened makes the backup of this session.
        self._without_backup = replace(config, backup_export=False)
        self._watchdog = watchdog
        self._pause = pause
        self._current: WoFFWatchdog | None = None
        self._incomplete = 0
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
            except InvalidConfigurationError as error:
                # It was valid at the start, so a folder does not answer at this moment.
                log.error("Could not use the campaign folder: %s", error)
                self._wait_to_retry()
                continue
            except Exception as error:  # noqa: BLE001 - thread boundary: the window tells the player
                # Trying again could repeat a failed migration and its backup.
                log.error("Could not open the database: %s", error)
                self.feed = CampaignFeed.FAILED
                self.database_ready.set()
                return
            if (game := find_campaign_data(config.watch_paths)) is not None:
                watchdog.real_pilots = SquadronHistory(game).pilot_names
            self._current = watchdog
            self.database_ready.set()
            config = self._without_backup
            folders = self._folders()
            self._incomplete = 0
            try:
                if watchdog.start():
                    self.feed = CampaignFeed.WATCHING
                    if self._stopping.is_set():
                        watchdog.request_stop()
                    # Closes everything before it returns.
                    watchdog.run_forever(partial(self._keep_going, watchdog, folders))
                    if not self._stopping.is_set():
                        continue  # A campaign folder came or went: watch the present ones.
            except Exception as error:  # noqa: BLE001 - thread boundary: the window tells the player
                log.error("Could not read the campaign: %s", error)
            self._wait_to_retry()

    def _wait_to_retry(self) -> None:
        if not self._stopping.is_set():
            self.feed = CampaignFeed.RETRYING
            self._stopping.wait(self._pause)

    def _folders(self) -> list[str]:
        return [path for path in self._config.watch_paths if os.path.isdir(path)]

    def _keep_going(self, watchdog: WoFFWatchdog, folders: list[str]) -> bool:
        """Notice when files are refused, and end the watchdog when its folders are not the present ones."""
        self._incomplete = 0 if watchdog.reconciliation_complete else self._incomplete + 1
        self.feed = (CampaignFeed.WATCHING if self._incomplete < _INCOMPLETE_LIMIT
                     else CampaignFeed.RETRYING)
        return self._folders() == folders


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
