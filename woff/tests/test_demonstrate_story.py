"""The Gate C demonstration passes on a sound story, tells a wrong one, and prints no name."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..rpg_import import RpgImport
from ..rpg_squadron import LOSSES
from .test_pilot_death_evidence import SHOT
from .test_rpg_import import A, B, Game, flight, member
from .test_rpg_world import rows

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "demonstrate_story.py"


def played(tmp_path: Path, *, another: bool = False, doubtful: bool = False) -> tuple[Game, Path]:
    game = Game(tmp_path, "Pilots")
    game.clock = "2026-01-01T00:00:00+00:00"
    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(flight(1, SHOT))
    game.dossier(3, member(A), member(B, "Killed"), missions=2)
    if doubtful:  # Two Dossiers of one date do not agree about the pilot.
        game.dossier(3, member(A), member(B, "Killed"), missions=2, status="Wounded")
    if another:
        game.slot = 2
        game.dossier(0, member(A), member(B), name="Another")
        [(pilot,)] = rows(game.db, "SELECT id FROM pilots WHERE name LIKE '%Another%'")
        game.engine.rpg.activate(pilot)
        game.log(flight(1))
        game.dossier(2, member(A), member(B), name="Another", missions=2)
    game.db.close()
    config = tmp_path / "config.json"
    config.write_text(json.dumps({
        "watch_paths": [str(game.folder)], "export_path": game.database_path,
        "discovery_log_path": str(tmp_path / "discovery.log"),
        "stability_timeout_sec": 0.5, "stability_check_interval_sec": 0.01}))
    return game, config


@pytest.mark.parametrize("damage", [
    "",
    "UPDATE rpg_states SET value = value + 1 WHERE state = 'stress'",
    "UPDATE rpg_events SET effectiveAt = '1916-09-03' WHERE eventType = 'mission_flown'",
])
def test_the_demonstration_of_the_story(tmp_path: Path, damage: str) -> None:
    game, config = played(tmp_path)
    if damage:
        with closing(sqlite3.connect(game.database_path)) as connection, connection:
            connection.execute(damage)
    source = Path(game.database_path).read_bytes()
    done = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config)],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == (1 if damage else 0), done.stdout + done.stderr
    assert done.stdout.rstrip().endswith("RESULT: FAIL" if damage else "RESULT: PASS")
    if not damage:
        assert "1 waiting conversations answered" in done.stdout and "0 older stories" in done.stdout
        assert "in 1 stories a friend was killed" in done.stdout
        assert "in 1 stories a goal was set" in done.stdout
        assert "in 1 stories the same loss lowered the spirits of the squadron" in done.stdout
    assert str(tmp_path) not in done.stdout and "Able" not in done.stdout and "Synthetic" not in done.stdout
    assert Path(game.database_path).read_bytes() == source


def test_the_demonstration_moves_an_older_story_in_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from scripts.demonstrate_story import demonstrate

    from ..config import load_config

    game, config = played(tmp_path)
    with closing(sqlite3.connect(game.database_path)) as connection, connection:
        for table in ("rpg_worlds", "rpg_events"):
            connection.execute(f"UPDATE {table} SET rulesetVersion = 2")
    source = Path(game.database_path).read_bytes()
    assert demonstrate(load_config(str(config)))
    assert "1 older stories" in capsys.readouterr().out and Path(game.database_path).read_bytes() == source
    monkeypatch.setattr("woff.rpg_grief.FRIEND", 19)
    assert not demonstrate(load_config(str(config)))
    assert any("a friend was killed" in line for line in capsys.readouterr().out.splitlines() if line.startswith("[FAIL]"))


def test_the_demonstration_sees_a_squadron_that_a_loss_does_not_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from scripts.demonstrate_story import demonstrate

    from ..config import load_config

    _, config = played(tmp_path)
    monkeypatch.setitem(LOSSES, "killed", 14)
    assert not demonstrate(load_config(str(config)))
    [failed] = [line for line in capsys.readouterr().out.splitlines() if line.startswith("[FAIL]")]
    assert "spirits of the squadron" in failed


def _older(connection: sqlite3.Connection) -> None:
    for table in ("rpg_worlds", "rpg_events"):
        connection.execute(f"UPDATE {table} SET rulesetVersion = 2")


def _older_and_waiting(connection: sqlite3.Connection) -> None:
    _older(connection)
    connection.execute("UPDATE rpg_worlds SET projectedAt = NULL")


@pytest.mark.parametrize(("another", "doubtful", "change"), [
    (True, False, None), (True, False, _older), (False, False, _older_and_waiting), (False, True, None)])
def test_the_demonstration_passes_on_every_sound_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], another: bool,
    doubtful: bool, change: Callable[[sqlite3.Connection], None] | None,
) -> None:
    from scripts.demonstrate_story import demonstrate

    from ..config import load_config

    game, config = played(tmp_path, another=another, doubtful=doubtful)
    if change is not None:
        with closing(sqlite3.connect(game.database_path)) as connection, connection:
            change(connection)
    passed = demonstrate(load_config(str(config)))
    told = capsys.readouterr().out
    assert passed, told
    assert f"in {1 + another} stories a friend was killed" in told


def test_the_demonstration_passes_while_a_goal_is_open(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from scripts.demonstrate_story import demonstrate

    from ..config import load_config

    game, config = played(tmp_path)
    with closing(DatabaseManager(game.database_path)) as db:
        [(pilot,)] = rows(db, "SELECT pilotId FROM rpg_worlds")
        RpgImport(db).set_goal(pilot, "one victory")
    assert demonstrate(load_config(str(config))), capsys.readouterr().out


def _refuses(self: RpgImport, pilot_id: str, read: object) -> None:
    self._update(pilot_id, read)  # type: ignore[arg-type]


def _forgets(self: RpgImport, pilot_id: str, read: object) -> None:
    try:
        with self._db.transaction(immediate=True), self._db.savepoint():
            self._update(pilot_id, read)  # type: ignore[arg-type]
    except ValueError:
        pass


@pytest.mark.parametrize("wrong", [None, _refuses, _forgets])
def test_the_demonstration_sees_an_import_that_a_failed_story_harms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    wrong: Callable[..., None] | None,
) -> None:
    from scripts.demonstrate_story import demonstrate

    from ..config import load_config

    _, config = played(tmp_path)
    if wrong is not None:
        monkeypatch.setattr(RpgImport, "_update_or_wait", wrong)
    assert demonstrate(load_config(str(config))) is (wrong is None)
    failed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("[FAIL]")]
    assert bool(failed) is (wrong is not None) and all("rules made to fail" in line for line in failed)
