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


def test_the_audit_shows_both(tmp_path):
    game = played(Game(tmp_path))
    game.db.close()
    Path(game.database_path).rename(tmp_path / "woff_data.db")
    done = subprocess.run(
        [sys.executable, str(ROOT / "diagnostico.py")], cwd=tmp_path, capture_output=True, text=True,
        encoding="utf-8", timeout=60,
        env={"HOME": str(tmp_path), "USERPROFILE": str(tmp_path), "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1",
             **({"SYSTEMROOT": os.environ["SYSTEMROOT"]} if sys.platform == "win32" else {})})
    assert done.returncode == 0, done.stderr
    assert "Body: Rested" in done.stdout and "Fatigue=" in done.stdout
