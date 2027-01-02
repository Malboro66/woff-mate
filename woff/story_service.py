"""The actions with which the player changes the squadron story and the papers of a career.

Each one opens the database for itself, in a thread of its own, so the window never waits and
the connection that reads stays read-only. ``Not now`` and ``Keep the current rules`` are
choices of the window: they stay in a small file beside the database, and never in it.
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from .database import DatabaseManager
from .rpg_events import RULESET_VERSION
from .rpg_import import RpgImport

log = logging.getLogger("WoFFWatch")


class StoryService:
    def __init__(self, database: str | Path,
                 rpg: Callable[[DatabaseManager], RpgImport] = RpgImport) -> None:
        self._database = Path(database)
        self._rpg = rpg
        self._file = self._database.with_name(f"{self._database.name}.choices.json")
        self._choices = self._read_choices()
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="story")

    def close(self) -> None:
        """Wait for the work in progress, which keeps the database open."""
        self._worker.shutdown(wait=True)

    # ── What writes in the database ──

    def begin(self, career: str, squadron_names: Iterable[str] = ()) -> Future[bool]:
        """Begin the story of one career. False when it did not begin and nothing changed."""
        names = tuple(squadron_names)
        return self._worker.submit(
            self._write, "squadron story, begin", lambda db: self._rpg(db).activate(career, names))

    def use_new_rules(self, career: str, squadron_names: Iterable[str] = ()) -> Future[bool]:
        """Move one story to the rules of this application, after a backup of the database."""
        names = tuple(squadron_names)

        def move(db: DatabaseManager) -> None:
            db.create_safety_backup()
            self._rpg(db).adopt_ruleset(career, names)

        return self._worker.submit(self._write, "squadron story, new rules", move)

    def answer(self, career: str, encounter: str, number: int) -> Future[bool]:
        """Keep the final answer to one encounter. False when it was not kept."""
        return self._worker.submit(
            self._write, "squadron story, answer", lambda db: self._rpg(db).answer(career, encounter, number))

    def set_goal(self, career: str, name: str) -> Future[bool]:
        """Keep the goal that the player sets for his pilot. False when it was not set."""
        return self._worker.submit(
            self._write, "squadron story, goal", lambda db: self._rpg(db).set_goal(career, name))

    def give_up_goal(self, career: str, key: str) -> Future[bool]:
        """Keep that the player gives up the goal. False when it stays."""
        return self._worker.submit(
            self._write, "squadron story, goal given up", lambda db: self._rpg(db).give_up_goal(career, key))

    def keep_papers(self, career: str, number: str | None, day: str | None, biography: str,
                    kingdom: str | None = None) -> Future[bool]:
        """Keep the player's words about his pilot. False when they were not kept."""
        return self._worker.submit(
            self._write, "pilot's papers", lambda db: db.keep_papers(career, number, day, biography, kingdom))

    def _write(self, action: str, change: Callable[[DatabaseManager], object]) -> bool:
        try:
            if not self._database.is_file():
                raise FileNotFoundError(self._database)
            with closing(DatabaseManager(str(self._database))) as db:
                change(db)
        except Exception as error:  # noqa: BLE001 - thread boundary: the window tells the player
            log.error("%s: nothing was changed: %s", action, type(error).__name__)
            return False
        return True

    # ── What the window remembers ──

    def postponed(self, career: str) -> bool:
        return self._choices["not_now"].get(career) is True

    def postpone(self, career: str) -> None:
        self._keep("not_now", career, True)

    def keeps_rules(self, career: str) -> bool:
        """Whether the player already refused the rules of this application."""
        return self._choices["kept_rules"].get(career) == RULESET_VERSION

    def keep_rules(self, career: str) -> None:
        self._keep("kept_rules", career, RULESET_VERSION)

    def _read_choices(self) -> dict[str, dict[str, object]]:
        try:
            stored = json.loads(self._file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            stored = {}
        except (OSError, ValueError) as error:
            log.warning("the choices of the window could not be read: %s", type(error).__name__)
            stored = {}
        found = stored if isinstance(stored, dict) else {}
        return {name: dict(kept) if isinstance(kept := found.get(name), dict) else {}
                for name in ("not_now", "kept_rules")}

    def _keep(self, name: str, career: str, value: object) -> None:
        self._choices[name][career] = value
        temporary = self._file.with_name(f"{self._file.name}.tmp")
        try:
            temporary.write_text(json.dumps(self._choices, indent=1), encoding="utf-8")
            os.replace(temporary, self._file)
        except OSError as error:
            # It still counts until the window closes.
            log.warning("the choice could not be kept: %s", type(error).__name__)
