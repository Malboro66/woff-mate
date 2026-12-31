"""The Gate A demonstration passes on a sound campaign, tells a failure, and prints no name."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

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
