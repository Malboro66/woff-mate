"""The simulator's own record of a squadron, read from the installed game on request.

``CampaignData/Squadrons/<squadron>.txt`` splits the war into dated periods and
``CampaignData/<Nation>Aces.txt`` names the pilots a period refers to, whose dated victories
and ranks, photo and biography are in ``CampaignData/Aces``. All of them ship with the game and are the same in every
campaign. Nothing is written, stored or copied.
"""
from __future__ import annotations

import logging
import re
import struct
from calendar import monthrange
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import TypeVar

from .ace_medals import medals_of
from .career_views import (
    AcePilot,
    AceRow,
    AceStanding,
    FallenAirman,
    HistoricalPilot,
    SquadronGap,
    SquadronPeriod,
    squadron_unit,
)
from .nation import NationCode, NationService
from .parsers.dossier_parser import WoFFDossierParser
from .rank_insignia import rank_insignia

log = logging.getLogger("WoFFWatch")

# The largest file of the installation examined has 0.9 MB.
_MAX_BYTES = 8 * 1024 * 1024
_MAX_TEXT_BYTES = 64 * 1024  # The longest biography examined has 6 KB.
_HEADER_LINES = 3  # Copyright, number of records, lines in each record.
_PERIOD_LINES = 70
_ACE_LINES = 20
_VICTORY_LINES = 9
_RANK_LINES = 10
_END = "EOR"
_COUNT = re.compile(r"[0-9]{1,6}")  # A damaged count could hold millions of digits, slow to convert.
# A damaged file can hold numbers too large for a character or a date.
_UNSUPPORTED = (ValueError, IndexError, OverflowError)
Result = TypeVar("Result")
_BLANKS = {"", "null", "spare", "none"}
# Squadron files name these nations differently from the files with their pilots.
_ACE_FILES = {"America": "USA", "Belgian": "Belgium"}
_ACE_NATIONS = {NationCode.GB: "Britain", NationCode.FR: "France", NationCode.DE: "Germany",
                NationCode.US: "USA", NationCode.BE: "Belgium"}
_NATION_NAMES = {**_ACE_NATIONS, NationCode.US: "United States"}
_ADJECTIVES = {NationCode.GB: "British", NationCode.FR: "French", NationCode.DE: "German",
               NationCode.US: "American", NationCode.BE: "Belgian"}
_FIRST_PLACES = 10
_NO_VICTORIES = {"0", "00"}
_ESCADRILLE = re.compile(r"\b(N|MS|SPA|SOP) ?(\d+)\b")
_FILE_NAME = re.compile(r"[\w' ()&-]+\.(txt|bmp)", re.IGNORECASE)  # The name comes from file content: never a path.


def find_campaign_data(watch_paths: Sequence[str]) -> Path | None:
    """The game folder that holds ``Squadrons``, at or beside a watched folder."""
    for watched in watch_paths:
        for folder in (Path(watched), Path(watched).parent):
            try:
                if (folder / "Squadrons").is_dir():
                    return folder
            except OSError:
                continue  # A folder that cannot be opened must not stop the window.
    return None


def _read(path: Path, limit: int = _MAX_BYTES) -> bytes:
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized")
    return data


def _records(lines: Sequence[str], count: str, size: int) -> list[list[str]]:
    """Every whole record; the header may state fewer, as the British pilots do, but not more."""
    records = []
    for start in range(0, len(lines) - size + 1, size):
        if lines[start + size - 1] != _END:
            break
        records.append(list(lines[start:start + size]))
    if not records or len(records) < int(count):
        raise ValueError("unsupported layout")
    return records


def _periods(path: Path) -> list[list[str]]:
    """Decode one squadron file: the Dossier cipher, whose key starts over after the header."""
    parser = WoFFDossierParser()
    key = parser._create_key(path.stem)
    lines = _read(path).splitlines()
    header = [parser._decode_lines([line], key)[0] for line in lines[:_HEADER_LINES]]
    if len(header) < _HEADER_LINES or header[2] != str(_PERIOD_LINES) or not _COUNT.fullmatch(header[1]):
        raise ValueError("unsupported layout")
    return _records(parser._decode_lines(lines[_HEADER_LINES:], key), header[1], _PERIOD_LINES)


def _plain_lines(path: Path, size: int) -> tuple[str, list[str]]:
    """The stated number of records and the lines after the header of an uncoded file."""
    lines = [line.strip() for line in _read(path).decode("cp1252", errors="replace").splitlines()]
    if len(lines) < 2 or lines[1] != str(size) or not _COUNT.fullmatch(lines[0]):
        raise ValueError("unsupported layout")
    return lines[0], lines[2:]


def read_records(path: Path, size: int) -> list[list[str]]:
    """The records of an uncoded file."""
    count, lines = _plain_lines(path, size)
    return _records(lines, count, size)


def _ace_records(path: Path) -> list[list[str]]:
    return read_records(path, _ACE_LINES)


def _is_of(record: list[str], path: Path, squadron: str) -> bool:
    """Whether a period is of the squadron: by the name of its file, or by one that it repeats."""
    return path.stem.casefold() == squadron.casefold() or squadron_unit(squadron) in {
        squadron_unit(record[index]) for index in (1, 52)}


def _victory_days(path: Path) -> tuple[date, ...]:
    """The day of every victory in one dated list."""
    count, lines = _plain_lines(path, _VICTORY_LINES)
    if int(count) == 0:
        raise ValueError("no dated record")  # Real files keep one empty record here.
    records = _records(lines, count, _VICTORY_LINES)
    if len(records) != int(count):
        raise ValueError("unsupported layout")
    days: list[date] = []
    for record in reversed(records):
        try:
            days.append(_day(record[1:4]))
        except _UNSUPPORTED:
            if not days:
                raise
            # A real list has one month 17. The lists run in order, so that victory was won by the day of the next one.
            days.append(days[-1])
    return tuple(reversed(days))


def _nation(record: list[str]) -> str:
    """The nation of a squadron record, as the files of aces name it."""
    nation = record[2].partition("Pilots")[0]
    return _ACE_FILES.get(nation, nation)


def _rank(path: Path, identifier: str, on: date) -> str:
    """The rank held on that day; where two records overlap, the one that starts later counts."""
    count, lines = _plain_lines(path, _RANK_LINES)
    held = [(_day(record[1:4]), index, record[7]) for index, record in enumerate(_records(lines, count, _RANK_LINES))
            if record[0] == identifier and _day(record[1:4]) <= on <= _day(record[4:7])]
    return _shown(max(held)[2]) if held else ""


def read_bitmap(path: Path, limit: int = _MAX_BYTES) -> bytes:
    """A whole bitmap; Qt would show the missing part of a shortened one as if it were a picture."""
    data = _read(path, limit)
    if len(data) < 54 or not data.startswith(b"BM"):
        raise ValueError("unsupported picture")
    start, _, width, height, _, bits, compression = struct.unpack_from("<IIiiHHI", data, 10)
    if (compression != 0 or width <= 0 or height == 0
            or len(data) < start + (width * bits + 31) // 32 * 4 * abs(height)):
        raise ValueError("unsupported picture")
    return data


def read_photograph(path: Path) -> bytes:
    """A JPEG that was not cut short: it still ends in its last marker, whatever padding follows."""
    data = _read(path)
    if not data.startswith(b"\xff\xd8") or not data.rstrip(b"\0\r\n").endswith(b"\xff\xd9"):
        raise ValueError("unsupported picture")
    return data


def _biography(path: Path) -> tuple[str, ...]:
    """The paragraphs, without the heading that repeats the name and the country."""
    lines = [line.strip() for line in _read(path, _MAX_TEXT_BYTES).decode("cp1252", errors="replace").strip().splitlines()]
    if len(lines) >= 2 and lines[1] and (len(lines) == 2 or not lines[2]):
        lines = lines[2:]
    return tuple(" ".join(line.split()) for line in lines if line)


def _day(parts: Sequence[str]) -> date:
    """Real files hold dates such as 31 September, read here as the last day of that month."""
    if max(map(len, parts)) > 4:
        raise ValueError("not a date")
    day, month, year = (int(part) for part in parts)
    if day == 31 and 1 <= month <= 12 and 1 <= year <= 9999:
        day = monthrange(year, month)[1]
    return date(year, month, day)


read_day = _day


def _shown(value: str) -> str:
    text = value.strip()
    return "" if text.casefold() in _BLANKS else text


def _full_name(ace: Sequence[str]) -> str:
    return " ".join(f"{ace[1]} {ace[2]}".split())


def _died(ace: Sequence[str], on: date) -> date | None:
    """The day of the death when it had happened by then."""
    try:
        died = _day(ace[6:9])
    except _UNSUPPORTED:
        return None
    return died if died <= on else None


class SquadronHistory:
    """Answers what the game records about one squadron on one day."""

    def __init__(self, campaign_data: Path) -> None:
        self._folder = campaign_data
        self._read_files: dict[Path, list[list[str]]] = {}
        self._strangers: set[tuple[str, ...]] | None = None
        self._victories: dict[str, tuple[date, ...]] = {}  # A ranking asks for hundreds of these files.

    def period(self, squadron: str, on: date, flown: str = "") -> SquadronPeriod | SquadronGap:
        """The matching period, or why no file states one for this exact squadron.

        ``flown`` is the squadron of the last flight or service record, which may name the file.
        """
        gap = SquadronGap.NO_PERIOD
        try:
            for path in self._candidates(squadron, flown):
                try:
                    record = self._record(path, squadron, on)
                except (OSError, *_UNSUPPORTED):
                    log.warning("squadron-history file skipped: unreadable-or-unsupported")
                    gap = SquadronGap.UNREADABLE
                    continue
                if record is not None:
                    return self._view(record, on, path)
        except OSError:
            log.warning("squadron-history unavailable: inaccessible-folder")
            gap = SquadronGap.UNREADABLE
        return gap

    def _candidates(self, squadron: str, flown: str) -> list[Path]:
        """The file named after the squadron, that of the last flight, then the same number.

        The game knows a squadron by the name of its file: `RFC-11`, `Esc 57`, `94th`. PilotLog
        writes that name, but the Dossier writes the one of the day: `11 RFC`, `Esc N 57 GC 11`,
        `9me Escadrille`. Only the file with the exact name is trusted without repeating it.
        """
        number = re.findall(r"\d+", squadron)
        files = sorted(path for path in (self._folder / "Squadrons").iterdir()
                       if path.suffix.casefold() == ".txt")
        named = [path for path in files if path.stem.casefold() == squadron.casefold()]
        known = [path for path in files if path not in named and path.stem.casefold() == flown.casefold()]
        # The first number is the squadron's; a French name may go on with the one of its group.
        return named + known + [path for path in files if path not in named and path not in known
                                and number and re.findall(r"\d+", path.stem) in (number, number[:1])]

    def _record(self, path: Path, squadron: str, on: date) -> list[str] | None:
        if path not in self._read_files:
            self._read_files[path] = _periods(path)
        for record in self._read_files[path]:
            if not _is_of(record, path, squadron):
                continue
            try:
                if _day(record[5:8]) <= on <= _day(record[8:11]):
                    return record
            except _UNSUPPORTED:
                continue  # One bad date hides its own period only.
        return None

    def _from_file(self, folder: str, name: str, read: Callable[[Path], Result]) -> Result | None:
        """What one optional file says, or None when it is missing, unsafe or unsupported."""
        if not _FILE_NAME.fullmatch(name):
            return None
        path = self._folder / folder / name
        try:
            return read(path) if path.is_file() else None  # Many records name a placeholder.
        except (OSError, *_UNSUPPORTED):
            log.warning("squadron-history detail skipped: unreadable-or-unsupported")
            return None

    def _emblem(self, record: list[str], path: Path) -> bytes | None:
        """The picture that the period names; many are installed only under the name of another period."""
        names = [record[50].strip()]
        if escadrille := _ESCADRILLE.search(record[1]):
            aircraft, number = escadrille.groups()
            # The game itself gives `N 12.bmp` to the escadrille while it was MS 12.
            names.append(f"{'N' if aircraft == 'MS' else aircraft} {number}.bmp")
        names += [f"{path.stem} Aero.bmp", f"{path.stem}.bmp"]
        return next((picture for name in names
                     if (picture := self._from_file("Squadrons", name, read_bitmap)) is not None), None)

    def _pilot(self, ace: list[str], nation: str, on: date, strangers: set[tuple[str, ...]]) -> HistoricalPilot:
        # Only a total of zero says something about one day of the war.
        victories = 0 if ace[11] in _NO_VICTORIES else self._scored(ace, on, strangers)
        rank = self._rank(ace, on)
        return HistoricalPilot(
            ace[0], _full_name(ace), rank, victories,
            self._from_file("Aces", ace[17], read_bitmap),
            self._from_file("Aces", ace[18], _biography) or (),
            medals_of(ace[0], ace[2], on), rank_insignia(nation, rank, on))

    def _scored(self, ace: list[str], on: date, strangers: set[tuple[str, ...]]) -> int | None:
        """Victories dated up to that day, the day included; None without a readable dated list.

        ``strangers`` are the ``_namesakes``, asked once for all the aces of a page: while one of their
        files cannot be read, each answer reads the aces of every nation again.
        """
        days = self._list(ace[9]) if tuple(ace) not in strangers else None
        return sum(day <= on for day in days) if days is not None else None

    def _list(self, name: str) -> tuple[date, ...] | None:
        days = self._victories.get(name)
        if days is None:
            days = self._from_file("Aces", name, _victory_days)
            if days is None:
                return None  # Asked again the next time: the file may only be busy.
            self._victories[name] = days
        return days

    def _rank(self, ace: list[str], on: date) -> str:
        """The rank of that day where the files date it, otherwise the one for the whole war."""
        ranks = re.sub(r"kill\.txt$", "Rank.txt", ace[9], flags=re.IGNORECASE)
        dated = (self._from_file("Aces/Ranks", ranks, lambda path: _rank(path, ace[0], on))
                 if ranks != ace[9] else None)
        return dated or _shown(ace[16])

    def _nation_scores(self, code: NationCode, on: date,
                       strangers: set[tuple[str, ...]]) -> list[tuple[int, NationCode, list[str]]]:
        """The aces of one nation with a victory dated by that day."""
        # Two real pilots carry one identifier, so it does not tell the airmen apart here.
        aces = {tuple(ace): ace for ace in _ace_records(self._folder / f"{_ACE_NATIONS[code]}Aces.txt")}.values()
        owners: dict[str, list[list[str]]] = {}
        for ace in aces:
            owners.setdefault(ace[9].casefold(), []).append(ace)
        scores = []
        for name, sharing in owners.items():
            if len(sharing) > 1:
                # Real pilots carry the list of another one: only the pilot who gives it its name keeps it.
                sharing = sorted((ace for ace in sharing if name.startswith(ace[2].casefold())),
                                 key=lambda ace: -len(ace[2]))[:1]
            scores += [(victories, code, ace) for ace in sharing if (victories := self._scored(ace, on, strangers))]
        return scores

    def _namesakes(self) -> set[tuple[str, ...]]:
        """The aces who name the list of a namesake of another nation, told by the total that each one states."""
        if self._strangers is not None:
            return self._strangers
        sharing: dict[str, list[tuple[str, list[str]]]] = {}
        complete = True
        for nation in _ACE_NATIONS.values():
            try:
                for ace in _ace_records(self._folder / f"{nation}Aces.txt"):
                    sharing.setdefault(ace[9].casefold(), []).append((nation, ace))
            except (OSError, *_UNSUPPORTED):
                complete = False  # Asked again the next time; who needs this nation reports it.
        strangers: set[tuple[str, ...]] = set()
        for shared in sharing.values():
            aces = [ace for _, ace in shared]
            if (len({nation for nation, _ in shared}) > 1 and len({ace[11] for ace in aces}) > 1
                    and len({_full_name(ace).casefold() for ace in aces}) > 1):
                days = self._list(aces[0][9])
                complete = complete and (days is not None or not self._named(aces[0][9]))
                owners = [ace for ace in aces if days is not None and ace[11].isdecimal() and int(ace[11]) == len(days)]
                strangers |= {tuple(ace) for ace in aces if owners and ace not in owners}
        if complete:
            self._strangers = strangers
        return strangers

    def _named(self, name: str) -> bool:
        """Whether the game has that list; many records name a placeholder."""
        return bool(_FILE_NAME.fullmatch(name)) and (self._folder / "Aces" / name).is_file()

    def ace_standing(self, pilot: AcePilot, all_nations: bool) -> AceStanding | None:
        """Where the career's pilot stands among the aces; None when the game's files cannot be read."""
        code = NationService(pilot.nation).nation_code
        every = all_nations or code is None
        try:
            strangers = self._namesakes()
            # The pilot's own nation first: an airman whom two nations claim counts there.
            nations = sorted(_ACE_NATIONS, key=lambda one: one is not code) if every or code is None else [code]
            scores = [score for nation in nations for score in self._nation_scores(nation, pilot.on, strangers)]
        except (OSError, *_UNSUPPORTED):
            log.warning("ace-standing unavailable: unreadable-or-unsupported")
            return None
        # Both nations then name the same list of victories.
        once = {score[2][9].casefold(): score for score in reversed(scores)}
        ranked = sorted(once.values(), key=lambda score: (-score[0], _full_name(score[2])))
        order: list[tuple[int, NationCode | None, list[str] | None]] = [*ranked]
        own = None
        if pilot.victories:
            own = sum(score[0] > pilot.victories for score in order)  # First among equals.
            order.insert(own, (pilot.victories, code, None))
        totals = [score[0] for score in order]

        def row(index: int) -> AceRow:
            victories, nation, ace = order[index]
            place, country = totals.index(victories) + 1, _NATION_NAMES[nation] if nation is not None else ""
            if ace is None:
                return AceRow(place, pilot.name, pilot.rank, country, victories, own=True)
            return AceRow(place, _full_name(ace), self._rank(ace, pilot.on), country, victories,
                          _died(ace, pilot.on))

        shown = set(range(min(_FIRST_PLACES, len(order))))
        if own is not None:
            shown |= {index for index in range(own - 1, own + 3) if 0 <= index < len(order)}
        rows: list[AceRow | int] = []
        next_index = 0
        for index in sorted(shown):
            if index > next_index:
                rows.append(index - next_index)
            rows.append(row(index))
            next_index = index + 1
        if next_index < len(order):
            rows.append(len(order) - next_index)
        return AceStanding(
            pilot.on, _ADJECTIVES[code] if code is not None else "", every, pilot.victories,
            own + 1 if own is not None else None, len(order), row(own - 1) if own else None, tuple(rows), pilot.fallen)

    def fallen(self, code: NationCode, first: date, last: date) -> tuple[FallenAirman, ...] | None:
        """The airmen of that side who died between two days; None when a file of its nations cannot be read."""
        # The pilot's own nation first: an airman whom two nations claim counts there.
        allies = [one for one in _ACE_NATIONS if one not in (code, NationCode.DE)]
        found: dict[tuple[str, date], FallenAirman] = {}
        try:
            for nation in [code] if code is NationCode.DE else [code, *allies]:
                for ace in _ace_records(self._folder / f"{_ACE_NATIONS[nation]}Aces.txt"):
                    died, name = _died(ace, last), _full_name(ace)
                    if died is None or died < first or not name:
                        continue
                    found.setdefault((name.casefold(), died), FallenAirman(
                        name, self._rank(ace, died), _ADJECTIVES[nation],
                        int(ace[11]) if _COUNT.fullmatch(ace[11]) else None, died))
        except (OSError, *_UNSUPPORTED):
            log.warning("fallen-airmen unavailable: unreadable-or-unsupported")
            return None
        return tuple(sorted(found.values(),
                            key=lambda airman: (airman.died_on, -(airman.victories or 0), airman.name)))

    def _nation_pilots(self, record: list[str]) -> dict[str, list[str]]:
        """The pilots of the nation that a squadron record names, by identifier."""
        records = self._nation_records(record)
        uses = Counter(ace[0] for ace in records)
        # An identifier given to two pilots names neither of them.
        return {ace[0]: ace for ace in records if uses[ace[0]] == 1}

    def _nation_records(self, record: list[str]) -> list[list[str]]:
        nation = _nation(record)
        try:
            # The nation comes from file content, so it may only be a plain name.
            return _ace_records(self._folder / f"{nation}Aces.txt") if nation.isalpha() else []
        except (OSError, *_UNSUPPORTED):
            log.warning("squadron-history names skipped: unreadable-or-unsupported")
            return []

    def pilot_names(self, squadron: str, flown: str = "") -> tuple[str, ...]:
        """The pilots of the squadron's nation that the game knows, in any squadron and year.

        Nothing when the file of the squadron cannot be read: one with the same number may
        belong to another nation.
        """
        try:
            for path in self._candidates(squadron, flown):
                try:
                    records = [record for record in _periods(path) if _is_of(record, path, squadron)]
                except (OSError, *_UNSUPPORTED):
                    log.warning("squadron-history names skipped: unreadable-or-unsupported")
                    return ()
                if records:
                    return tuple(map(_full_name, self._nation_records(records[0])))
        except OSError:
            log.warning("squadron-history unavailable: inaccessible-folder")
        return ()

    def _view(self, record: list[str], on: date, path: Path) -> SquadronPeriod:
        ids = list(dict.fromkeys(shown for value in record[39:49] if (shown := _shown(value))))
        aces, nation = self._nation_pilots(record), _nation(record)
        counted = any(ace in aces and aces[ace][11] not in _NO_VICTORIES for ace in ids)
        strangers = self._namesakes() if counted else set()
        pilots = tuple(pilot for ace in ids if ace in aces
                       if (pilot := self._pilot(aces[ace], nation, on, strangers)).name)
        aircraft = dict.fromkeys(shown for value in record[11:39:4] if (shown := _shown(value)))
        return SquadronPeriod(
            name=record[1].strip(), seen_on=on, starts_on=_day(record[5:8]), ends_on=_day(record[8:11]),
            base=_shown(record[3]), sector=_shown(record[49]), aircraft=tuple(aircraft),
            role=_shown(record[53]), quality=_shown(record[55]),
            supplies=_shown(record[58]), personnel=_shown(record[59]),
            pilots=pilots, unnamed_pilots=len(ids) - len(pilots),
            emblem=self._emblem(record, path), other_names=(path.stem, *dict.fromkeys(
                one[index].strip() for one in self._read_files[path] for index in (1, 52))))
