"""Fictional simulator files in the layout and cipher of the installed game."""
from __future__ import annotations

from pathlib import Path
import struct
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
    record[50] = f"{short} (late).bmp"
    record[49], record[52], record[53] = "Test Sector", short, "Fighter"
    record[55], record[58], record[59], record[69] = "Good", "Shortage of ac", "No Man Power Issues to Report", "EOR"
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


def ace_record(identifier: str, surname: str, *, victories: str = "xxKill.txt", total: str = "05"
               ) -> list[str]:
    record = [identifier, "Fictional", surname, *["NULL"] * 16, "EOR"]
    record[9], record[11], record[16] = victories, total, "Lieutenant"
    record[17], record[18] = f"{surname}.bmp", f"{surname}.txt"
    return record


def victory_file(folder: Path, name: str, days: Sequence[Day], *, count: Optional[str] = None) -> Path:
    lines = [count or f"{len(days):02}", "9"]
    for number, day in enumerate(days):
        lines += [f"Kill{number}", *day, "Fictional Type", "NA", "Fictional place", "", "EOR"]
    path = folder / "Aces" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join([*lines, "EOF"]), encoding="cp1252")
    return path


def picture_file(folder: Path, name: str, width: int = 6, height: int = 8) -> bytes:
    """A plain 24-bit bitmap, written without any game picture."""
    pixels = (b"\x40\x60\x80" * width).ljust((3 * width + 3) // 4 * 4, b"\0") * height
    data = (b"BM" + struct.pack("<IHHI", 54 + len(pixels), 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0) + pixels)
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return data


def rank_file(folder: Path, name: str, held: Sequence[tuple[str, Day, Day, str]]) -> None:
    lines = [f"{len(held):02}", "10"]
    for identifier, start, end, rank in held:
        lines += [identifier, *start, *end, rank, "Spare", "EOR"]
    path = folder / "Aces" / "Ranks" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*lines, "EOF"]), encoding="cp1252")


def ace_file(folder: Path, nation: str = "Testland") -> Path:
    lines = ["2", "20", *ace_record("TestAce1", "Alder", victories="AlderKill.txt"),
             *ace_record("TestAce3", "Elm")]
    victory_file(folder, "AlderKill.txt", [("30", "03", "1917"), ("01", "04", "1917"), ("06", "04", "1917")])
    path = folder / f"{nation}Aces.txt"
    path.write_text("\n".join(lines), encoding="cp1252")
    return path
