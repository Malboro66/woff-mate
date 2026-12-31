"""The Gate A demonstration passes on a sound campaign, tells a failure, and prints no name."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import ModuleType

import pytest

from ..config import WatchdogConfig
from .test_same_name_career import OLD, Slot

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "demonstrate_recovery.py"


@pytest.mark.parametrize("sound", [True, False])
def test_the_demonstration(tmp_path: Path, sound: bool) -> None:
    root = tmp_path / "Pilots"
    root.mkdir()
    slot = Slot(root, None, None)
    slot.dossier(1)
    slot.log(8)
    slot.squads(OLD)
    if not sound:  # The second flight has no date, so the import cannot keep it.
        with (root / "Pilot1Log.txt").open("a", encoding="ascii") as log:
            log.write("99;99;1917;10;30;Arras;A Field;OP;SE.5a;;45;100;SE.5a;A Squadron;troops;Target;N50;E2;;Lost.\n")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"watch_paths": [str(root)], "export_path": str(tmp_path / "none.sqlite"),
                                  "discovery_log_path": str(tmp_path / "discovery.log"),
                                  "stability_timeout_sec": 0.5, "stability_check_interval_sec": 0.01}))
    done = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), "--kills", "1"],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == (0 if sound else 1), done.stdout + done.stderr
    assert done.stdout.rstrip().endswith("RESULT: PASS" if sound else "RESULT: FAIL")
    assert ("[FAIL]" in done.stdout) is not sound
    assert str(root) not in done.stdout and "Hartley" not in done.stdout
    assert not (tmp_path / "none.sqlite").exists()


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("demonstrate_recovery", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("damage", [
    "", "DELETE FROM diary_entries", "UPDATE missions SET result = ''", "DELETE FROM squad_members",
])
def test_a_loss_in_the_own_database_is_seen(tmp_path: Path, damage: str) -> None:
    script = _script()
    root = tmp_path / "Pilots"
    root.mkdir()
    slot = Slot(root, None, None)
    slot.dossier(1)
    slot.log(8)
    database = tmp_path / "own.sqlite"
    assert script.run_import(WatchdogConfig(
        watch_paths=[str(root)], export_path=str(database), discovery_log_path=str(tmp_path / "d.log"),
        stability_timeout_sec=0.5, stability_check_interval_sec=0.01))
    had = script.records(database)
    assert script.stored(database) == {1: {"log": 1, "claims": 0}}
    if damage:
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute(damage)
    assert bool(script.lost_records(had, database)) is bool(damage)


def test_files_without_a_dossier_are_not_a_pilot(tmp_path: Path) -> None:
    Slot(tmp_path, None, None).log(8)
    assert _script().stated([str(tmp_path)]) == {}


def test_a_demonstration_without_interruptions_is_refused(tmp_path: Path) -> None:
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--config", str(config), "--kills", "0"],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 2 and "at least 1" in result.stderr and "PASS" not in result.stdout
