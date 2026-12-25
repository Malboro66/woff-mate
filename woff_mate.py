#!/usr/bin/env python3
"""One program: reads the campaign, opens the career window and keeps it up to date.

On Windows, open ``WoFF Mate.cmd``. The same from a terminal: ``python woff_mate.py``.
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sqlite3
import sys
import time
from pathlib import Path

from woff.campaign_import import CampaignImport, StoredChanges
from woff.career_views import CampaignFeed
from woff.command_contract import ExitCode, emit_diagnostic
from woff.config import InvalidConfigurationError, WatchdogConfig, load_config
from woff.squadron_history import find_campaign_data
from woff.story_service import StoryService
from woff_desktop import DatabasePresentation, database_presentation
from woff_query import connect_db

try:
    from PySide6.QtCore import QLockFile, QObject, Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

    from woff.p0_desktop.painting import ASSETS, heading_families
    from woff.p0_desktop.window import P0Window
    from woff.ui_theme import stylesheet
except ImportError:
    emit_diagnostic('[ERROR] The window needs PySide6. Run: pip install -e ".[ui]"')
    raise SystemExit(int(ExitCode.USAGE_ERROR)) from None

_TICK_MS = 1000
_LONGEST_WAIT = 5  # Ticks. A long import shows its progress instead of waiting for its end.
_SMOKE_SECONDS = 60
_LOG_NAME = "woff_mate.log"
_WAITING = {
    CampaignFeed.READING: "Reading your campaign…",
    CampaignFeed.RETRYING: "Your campaign cannot be read right now.\nWoFF Mate tries again by itself.",
    CampaignFeed.FAILED: "Your career records could not be opened.\nClose WoFF Mate and open it again.",
}


class Program(QObject):
    """Opens the window with the first career, then shows whatever the import stores."""

    def __init__(self, importing: CampaignImport, database: str, game: Path | None,
                 config: WatchdogConfig, file: Path) -> None:
        super().__init__()
        self._importing = importing
        self._database = database
        self._game = game
        self._config = config
        self._file = file
        self._changes = StoredChanges(lambda: connect_db(database))
        self._due = 0  # Ticks since the oldest change that is not on screen yet.
        self._presentation: DatabasePresentation | None = None
        self._stories: StoryService | None = None
        self.window: P0Window | None = None
        self.waiting = QLabel(_WAITING[CampaignFeed.READING])
        self.waiting.setObjectName("waiting")
        self.waiting.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.waiting.setWindowTitle("WoFF Mate")
        self.waiting.setWindowIcon(QIcon(str(ASSETS / "branding/woff_mate_app.ico")))
        self.waiting.setStyleSheet(stylesheet(heading_families()))
        self.waiting.setWordWrap(True)
        self.waiting.resize(720, 320)
        self.waiting.show()
        self._timer = QTimer(self, interval=_TICK_MS)
        self._timer.timeout.connect(self.tick)
        self._timer.start()

    def tick(self) -> None:
        if not self._importing.database_ready.is_set():
            return
        if self.window is None:
            self._open()
        else:
            self._follow(self.window)

    def close(self) -> None:
        self._timer.stop()
        self._changes.close()
        if self._stories is not None:
            self._stories.close()

    def _open(self) -> None:
        self._changes.seen()  # What is stored from now on must reach the window.
        try:
            presentation = database_presentation(self._database, self._game)
        except (OSError, sqlite3.Error, ValueError):
            presentation = None
        feed = self._importing.feed
        if presentation is None or not presentation.careers:
            self.waiting.setText(_no_pilot(self._config, self._file) if feed is CampaignFeed.WATCHING
                                 else _WAITING[feed])
            return
        self._presentation = presentation
        self._stories = StoryService(self._database)
        self.window = P0Window(live=presentation, story_actions=self._stories)
        self.window.show_feed(feed)
        self.window.fit_to_screen()
        self.window.show()
        self.waiting.close()

    def _follow(self, window: P0Window) -> None:
        window.show_feed(self._importing.feed)
        changed = self._changes.seen()
        if not changed and not self._due:
            return
        self._due += 1
        # A mission is stored in several steps: wait for a quiet moment, but not for ever.
        if changed and self._due < _LONGEST_WAIT:
            return
        if self._presentation is not None and self._presentation.read_careers() and window.refresh():
            self._due = 0


def _no_pilot(config: WatchdogConfig, file: Path) -> str:
    """An empty career list is often another folder than the one of the game."""
    folders = [Path(path) for path in config.watch_paths]
    names = "\n".join(map(str, folders))
    if any(any(folder.glob("Pilot*Dossier.txt")) for folder in folders):
        log_file = Path(config.export_path).resolve().parent / _LOG_NAME
        return f"A pilot was found, but the file could not be read.\n\nFolder:\n{names}\n\nDetails:\n{log_file}"
    text = ("No pilot yet.\nCreate a pilot in the game and the career opens here by itself."
            f"\n\nLooking for pilots in:\n{names}")
    if file.exists():
        text += f"\n\nIf your game is somewhere else, close WoFF Mate and correct watch_paths in:\n{file}"
    return text


def _tell(message: str, quiet: bool) -> None:
    """A double click shows no terminal, so what is wrong needs a window of its own."""
    emit_diagnostic(f"[ERROR] {message}")
    if not quiet:
        QMessageBox.critical(None, "WoFF Mate", message)


def _keep_log(config: WatchdogConfig) -> logging.Handler:
    """Without a terminal, the messages of the import go to a small file beside the database."""
    folder = Path(config.export_path).resolve().parent
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        folder / _LOG_NAME, maxBytes=1_000_000, backupCount=1, encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)-8s  %(message)s"))
    root = logging.getLogger()
    root.setLevel(getattr(logging, config.log_level))
    root.addHandler(handler)
    return handler


def _run(app: QApplication, config: WatchdogConfig, file: Path, lock: QLockFile, smoke: bool) -> int:
    importing = CampaignImport(config)
    program = Program(importing, config.export_path, find_campaign_data(config.watch_paths), config, file)
    importing.start()
    try:
        if not smoke:
            return app.exec()
        deadline = time.monotonic() + _SMOKE_SECONDS
        while program.window is None or importing.feed is not CampaignFeed.WATCHING:
            if time.monotonic() > deadline or importing.feed is CampaignFeed.FAILED:
                return int(ExitCode.RUNTIME_ERROR)
            app.processEvents()
            time.sleep(0.01)
        return int(ExitCode.SUCCESS)
    finally:
        program.close()
        for widget in app.topLevelWidgets():
            widget.hide()  # The last file in progress may still take a moment.
        app.processEvents()
        if importing.stop():
            lock.unlock()  # Otherwise the end of the process frees it.


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="WoFF Mate - read the campaign and show its careers in one window")
    parser.add_argument("--config", default="config.json", help="Path to config.json")
    parser.add_argument("--smoke", action="store_true", help="Read the campaign, open the window, then exit")
    args = parser.parse_args(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    assert isinstance(app, QApplication)
    try:
        config = load_config(args.config)
    except InvalidConfigurationError as error:
        _tell(f"The configuration cannot be used: {error}\n\n{Path(args.config).resolve()}", args.smoke)
        return int(ExitCode.USAGE_ERROR)
    if not any(os.path.isdir(path) for path in config.watch_paths):
        file = Path(args.config).resolve()
        _tell("The campaign folder was not found. "
              + ("" if file.exists() else "Copy config.example.json to the file below. ")
              + f"Write the path of the Pilots folder under watch_paths in this file:\n\n{file}", args.smoke)
        return int(ExitCode.USAGE_ERROR)
    try:
        handler = _keep_log(config)
    except OSError as error:
        _tell(f"The folder of the database cannot be used: {error}", args.smoke)
        return int(ExitCode.USAGE_ERROR)
    lock = QLockFile(f"{Path(config.export_path).resolve()}.lock")
    try:
        if not lock.tryLock(0):
            _tell("WoFF Mate is already open.", args.smoke)
            return int(ExitCode.USAGE_ERROR)
        return _run(app, config, Path(args.config).resolve(), lock, args.smoke)
    finally:
        logging.getLogger().removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    raise SystemExit(main())
