"""The squadron story in the terminal tools. Data is invented."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

import woff_query
from woff_query import Colors, connect_db

from ..repositories.career_reader import CareerReader
from ..story_summary import story_lines
from .test_rpg_import import A, B, Game, flight, member, played

ROOT = Path(__file__).resolve().parents[2]


def _shown(game: Game, capsys: pytest.CaptureFixture[str]) -> str:
    with closing(connect_db(game.database_path)) as connection:
        woff_query.show_rpg_stats(connection, game.pilot, Colors(enabled=False))
    return capsys.readouterr().out


def test_a_career_without_the_story_keeps_the_older_values(tmp_path, capsys):
    game = Game(tmp_path)
    game.dossier(0, member(A))
    game.log(flight(1))
    text = _shown(game, capsys)
    assert "RPG State (Phase 2)" in text and "Fatigue:" in text and "Squadron story" not in text
    game.db.close()


def test_the_story_is_told_in_words_without_a_number(tmp_path, capsys):
    game = played(Game(tmp_path))
    text = _shown(game, capsys)
    for line in ("Body: Rested", "Spirits: Steady", "Nerves: Calm", "Known for: nothing yet",
                 "Alex Able: neutral toward the pilot"):
        assert f"  {line}\n" in text
    assert text.count("(created by WoFF Mate)") == 2 and "Blair Baker" not in text  # He was killed.
    assert "Fatigue" not in text and "/100" not in text
    assert not re.search(r"\d", text.replace("Story began after: 1916-09-01", ""))
    game.dossier(12, member(A), member(B, "Killed"), status="Retired")
    ended = _shown(game, capsys)
    assert "Career: ended" in ended and "Body" not in ended and "Alex Able" in ended
    game.db.close()


def test_an_older_database_has_no_story(tmp_path):
    game = Game(tmp_path)
    game.dossier(0, member(A))
    with game.db.transaction() as connection:
        connection.execute("DROP TABLE rpg_worlds")
    with closing(connect_db(game.database_path)) as connection:
        assert story_lines(connection, game.pilot) is None
    game.db.close()


def _audit(game: Game, folder: Path) -> str:
    game.db.close()
    Path(game.database_path).rename(folder / "woff_data.db")
    environment = {"HOME": str(folder), "USERPROFILE": str(folder), "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"}
    if sys.platform == "win32":
        environment["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    done = subprocess.run([sys.executable, str(ROOT / "diagnostico.py")], cwd=folder, capture_output=True,
                          text=True, encoding="utf-8", timeout=60, env=environment)
    assert done.returncode == 0, done.stderr
    return done.stdout


def _damage(game: Game) -> None:
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_events SET payload = '{' WHERE rowid = (SELECT max(rowid) FROM rpg_events)")


def test_the_audit_shows_both(tmp_path):
    text = _audit(played(Game(tmp_path)), tmp_path)
    assert "Body: Rested" in text and "Fatigue=" in text


def test_the_audit_shows_a_story_without_a_flight(tmp_path):
    game = Game(tmp_path)
    game.dossier(0, member(A))
    game.activate()
    text = _audit(game, tmp_path)
    assert "No RPG stats calculated!" in text and "Body: Rested" in text


def test_a_story_that_cannot_be_read_stops_nothing(tmp_path, capsys):
    game = played(Game(tmp_path))
    _damage(game)
    assert "Story: could not be read. Your records were not changed." in _shown(game, capsys)
    text = _audit(game, tmp_path)
    assert "Story: could not be read." in text and "5. TABLE: diary_entries" in text


def test_an_import_in_progress_is_never_half_shown(tmp_path, monkeypatch):
    game = played(Game(tmp_path))
    with closing(connect_db(game.database_path)) as connection:
        before = story_lines(connection, game.pilot)
        original = CareerReader.story_events

        def slow(reader: CareerReader, world: str):
            events = original(reader, world)
            game.dossier(12, member(A), member(B, "Killed"), status="Retired")
            return events

        monkeypatch.setattr(CareerReader, "story_events", slow)
        assert story_lines(connection, game.pilot) == before
        monkeypatch.undo()
        assert story_lines(connection, game.pilot) != before
    game.db.close()
