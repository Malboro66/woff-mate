"""The weather that the simulator prepared for one flight, in words, from its own weather file."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

_MAX_BYTES = 4 * 1024 * 1024
_FILE_NAME = re.compile(r"[^\\/:*?\"<>|.][^\\/:*?\"<>|]*\.xml", re.IGNORECASE)
_DEGREES = re.compile(r"([NSEW])(\d{1,3}) (\d{1,2})")
_EIGHTHS = re.compile(r"(\d)[_ -]*8ths")


def weather_of_flight(mission_log: str, written_ns: int, name: str,
                      latitude: float | None, longitude: float | None) -> str:
    """The weather at one place, empty when the file is missing or may belong to another flight.

    The game rewrites its weather file while it prepares a flight, before it
    writes mission.log. A weather file newer than the log is of a later flight.
    """
    if latitude is None or longitude is None or not _FILE_NAME.fullmatch(name):
        return ""
    try:
        # The game's folder is beside the one of the logs, or holds it.
        beside = Path(mission_log).parent.parent
        files = [folder / name for folder in (beside / "weather", *beside.glob("*/weather"))
                 if (folder / name).is_file()]
        if len(files) != 1:
            return ""
        with files[0].open("rb") as source:
            status = os.fstat(source.fileno())
            if status.st_mtime_ns > written_ns or status.st_size > _MAX_BYTES:
                return ""
            data = source.read(_MAX_BYTES + 1)
            after = os.fstat(source.fileno())
            if (after.st_mtime_ns, after.st_size) != (status.st_mtime_ns, status.st_size):
                return ""  # The game was preparing the next flight.
        if len(data) > _MAX_BYTES or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            return ""
        return _weather_at(ET.fromstring(data), latitude, longitude)
    except (OSError, ValueError, LookupError, ET.ParseError):
        return ""


def _weather_at(root: ET.Element, latitude: float, longitude: float) -> str:
    cells = root.findall("WeatherObject")
    if not cells:  # One weather everywhere.
        background = root.find("BackgroundWeather")
        return "" if background is None else _words(background)
    here = [cell for cell in cells if _covers(cell, latitude, longitude)]
    said = {_words(cell) for cell in here}
    return said.pop() if len(said) == 1 else ""


def _degrees(raw: str) -> float | None:
    match = _DEGREES.fullmatch(raw.strip().upper())
    if match is None:
        return None
    value = int(match[2]) + int(match[3]) / 60
    return -value if match[1] in "SW" else value


def _covers(cell: ET.Element, latitude: float, longitude: float) -> bool:
    points = cell.findall("Bounds/Point")
    north = [_degrees(point.get("Lat", "")) for point in points]
    east = [_degrees(point.get("Lon", "")) for point in points]
    rows = [value for value in north if value is not None]
    columns = [value for value in east if value is not None]
    if not points or len(rows) != len(points) or len(columns) != len(points):
        return False
    return min(rows) <= latitude < max(rows) and min(columns) <= longitude < max(columns)


def _words(cell: ET.Element) -> str:
    """The name of a cloud file is more exact than the kind of rain, which the engine shares."""
    layers = cell.findall("CloudLayer")
    files = [layer.get("cloudfile", "").casefold() for layer in layers]
    named = " ".join(files)
    if "thunder" in named or any(
            layer.get("Lightning", "").casefold() not in ("", "nolightning") for layer in layers):
        return "Thunderstorm"
    falling = cell.get("precipType", "").casefold()
    if "rain" in falling.replace("norain", "") or "snow" in falling:
        for word in ("sleet", "snow", "drizzle"):
            if word in named:
                return word.capitalize()
        return "Snow" if "snow" in falling else "Rain"
    if "fog" in named:
        return "Fog"
    low = [file for file in files if file and "cirr" not in file]
    eighths = [int(match[1]) for file in low if (match := _EIGHTHS.search(file))]
    if len(eighths) < len(low):
        return "Cloudy"
    cover = max(eighths, default=0)
    if cover == 0:
        return "High cloud" if any("cirr" in file for file in files) else "Clear sky"
    return "Few clouds" if cover < 3 else "Scattered clouds" if cover < 5 else (
        "Broken cloud" if cover < 8 else "Overcast")
