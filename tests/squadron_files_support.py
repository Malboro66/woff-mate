"""Fictional simulator files in the layout and cipher of the installed game."""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from woff.tests.test_dossier_parser import _encode_dossier

Day = tuple[str, str, str]


def period(start: Day, end: Day, *, base: str = "Cedar Field", short: str = "Cedar 9",
           aces: Sequence[str] = ("TestAce1", "TestAce2"), nation: str = "Testland") -> list[str]:
    record = ["Spare"] * 70
    record[0:4] = [f"{short} Operational", f"{short} in full", f"{nation}Pilots01", base]
    record[5:11] = [*start, *end]
    for index, name in enumerate(("Scout A", "Scout A", "Scout B")):
        record[11 + 4 * index] = name
    record[39:49] = [*aces, *["NULL"] * (10 - len(aces))]
    record[49], record[52], record[53] = "Test Sector", short, "Fighter"
    record[55], record[58], record[59], record[69] = "Good", "Few aircraft", "At strength", "EOR"
    return record


def squadron_file(folder: Path, name: str, periods: Sequence[Sequence[str]],
                  *, count: Optional[str] = None) -> Path:
    header = ["Fictional header", count or str(len(periods)), "70"]
    body = [line for record in periods for line in record]
    path = folder / "Squadrons" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"".join(_encode_dossier([line], name) for line in header)
                     + _encode_dossier(body, name))
    return path


def ace_file(folder: Path, nation: str = "Testland") -> Path:
    aces = [["TestAce1", "Fictional", "Alder"], ["TestAce3", "Fictional", "Elm"]]
    lines = ["2", "20"]
    for ace in aces:
        lines += [*ace, *["NULL"] * 16, "EOR"]
    path = folder / f"{nation}Aces.txt"
    path.write_text("\n".join(lines), encoding="cp1252")
    return path
