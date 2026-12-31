"""The Gate C demonstration passes on a sound story, tells a wrong one, and prints no name."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from .test_pilot_death_evidence import SHOT
from .test_rpg_import import A, B, Game, flight, member

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "demonstrate_story.py"


@pytest.mark.parametrize("damage", [
    "",
    "UPDATE rpg_states SET value = value + 1 WHERE state = 'stress'",
    "UPDATE rpg_events SET effectiveAt = '1916-09-03' WHERE eventType = 'mission_flown'",
])
def test_the_demonstration_of_the_story(tmp_path: Path, damage: str) -> None:
    game = Game(tmp_path, "Pilots")
    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(flight(1, SHOT))
    game.dossier(3, member(A), member(B, "Killed"), missions=2)
    game.db.close()
    if damage:
        with closing(sqlite3.connect(game.database_path)) as connection, connection:
            connection.execute(damage)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({
        "watch_paths": [str(game.folder)], "export_path": game.database_path,
        "discovery_log_path": str(tmp_path / "discovery.log"),
        "stability_timeout_sec": 0.5, "stability_check_interval_sec": 0.01}))
    source = Path(game.database_path).read_bytes()
    done = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config)],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == (1 if damage else 0), done.stdout + done.stderr
    assert done.stdout.rstrip().endswith("RESULT: FAIL" if damage else "RESULT: PASS")
    if not damage:
        assert "1 waiting conversations answered" in done.stdout
    assert str(tmp_path) not in done.stdout and "Able" not in done.stdout and "Synthetic" not in done.stdout
    assert Path(game.database_path).read_bytes() == source
