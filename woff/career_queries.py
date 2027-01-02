"""Stored careers as the immutable screen snapshots of ``ui_contracts``.

Every request opens the database again, reads one consistent generation and closes it,
so a new request shows what the watchdog has imported since. Nothing is written.
"""
from __future__ import annotations

import logging
import re
import sqlite3
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import TypeVar

from .career_selection import list_careers
from .career_views import (
    DEAD,
    AcePilot,
    CampaignMap,
    CareerFigures,
    CareerMember,
    CareerNotes,
    CareerStory,
    ClaimOutcomes,
    ClaimRecord,
    ClaimsBook,
    Companion,
    DaysWithoutFlying,
    Decoration,
    FallenAirman,
    FlightGroup,
    MapFlight,
    MapPlace,
    Memorial,
    MissionClaim,
    MissionReport,
    OtherFlight,
    PilotPapers,
    PlannedPoint,
    ServiceEntry,
    ServiceKind,
    ServicePosting,
    ServiceRecord,
    StoryState,
)
from .models import OBSERVER
from .nation import NationService
from .normalization import (
    normalize_date,
    normalize_place,
    normalize_status,
    normalize_time,
    status_group,
)
from .pilot_papers import Document, suggested_document
from .rank_insignia import rank_insignia
from .repositories.career_reader import CareerReader, Row
from .repositories.mission import is_pilot_claims
from .rpg_ranks import is_promotion
from .starting_items import BAVARIAN, PRUSSIAN, starting_items, suggested_kingdom
from .story_queries import story, story_key
from .ui_contracts import (
    Completeness,
    ContractVersion,
    DiaryEntryId,
    DiaryEntryView,
    FailureCode,
    FieldUnavailable,
    FieldValue,
    Freshness,
    MissionId,
    MissionOrderPolicy,
    MissionsSnapshot,
    MissionSummary,
    OperationsSnapshot,
    PilotDossierSnapshot,
    PilotId,
    PilotIdentityView,
    PilotStatistics,
    SanitizedFailure,
    ScreenState,
    SnapshotEnvelope,
    SnapshotReason,
    SourceAuthority,
    SquadronIdentityView,
    SquadronMemberId,
    SquadronMemberView,
    SquadronSnapshot,
    SystemStatusSnapshot,
    UnavailableReason,
    WarDiarySnapshot,
    Warning,
    WarningCode,
)

log = logging.getLogger("WoFFWatch")
CONTRACT = ContractVersion("career-database-v1")
RECENT_MISSIONS = 5
_ORDER = MissionOrderPolicy.NEWEST_FIRST_STABLE_ID
_NOT_SUPPLIED = UnavailableReason.NOT_SUPPLIED
_UNKNOWN = UnavailableReason.UNKNOWN
_SERVICE_ENDED = {"KIA", "PoW", "MIA", "Invalided Out", "Survived War"}  # As normalize_status writes them.
_DEATH_RESULTS = ("died in line of duty", "kia")
_FIT_TO_FLY = frozenset({"active", "in service"})
# The sentences of PilotSquads seen in real files.
_ENLISTED = re.compile(r"Enlisted\b", re.IGNORECASE)
_ALLOCATED = re.compile(r"New Personal Aircraft Allocated:\s*(.*\S)", re.IGNORECASE)
_WITHDRAWN = re.compile(r"Outdated Aircraft Withdrawn:", re.IGNORECASE)  # Of the squadron, not of the pilot.
_STATED_RANK = re.compile(r"\brank:\s*([^.]*[^.\s])", re.IGNORECASE)

Connect = Callable[[], sqlite3.Connection]
Result = TypeVar("Result")
Read = Callable[[CareerReader], Result]


@dataclass(frozen=True)
class StoredCareer:
    """What tells one stored career from another, homonyms included."""

    pilot_id: PilotId
    display_name: FieldValue[str]
    source_slot: FieldValue[int]
    service: FieldValue[str]
    squadron: FieldValue[str]


def _text(value: object) -> FieldValue[str]:
    text = value.strip() if isinstance(value, str) else ""
    return FieldValue.known(text) if text else FieldValue.unavailable(_NOT_SUPPLIED)


def _companion_aircraft(airman: Row, flown: object) -> FieldValue[str]:
    """The model as the player reads it; mission.log adds its paint, as in `DH2_Sqd` and `DH2_SQ1`."""
    def model(value: object) -> str:
        return re.sub(r"_(?:Sqd|(?:SQ|AC|QC)\d+)$", "", str(value or "").strip(), flags=re.IGNORECASE)

    own = _text(flown)
    mine, his = model(airman["aircraft"]), model(airman["companionAircraft"])
    if his and his.casefold() == mine.casefold() and own.value:
        return own
    return _text(his.replace("_", " "))


def _flight_letter(squadron: object) -> str:
    """The flight in a squadron as mission.log names it: `B` in `RFC-11-B`."""
    named = re.search(r"-([A-Z])$", str(squadron or ""))
    return named[1] if named else ""


def _companion(airman: Row, flown: object) -> Companion:
    return Companion(_text(airman["name"]), _companion_aircraft(airman, flown))


def _other_flights(airmen: Sequence[Row], flown: object) -> tuple[OtherFlight, ...]:
    flights: dict[str, list[Companion]] = {}
    for airman in airmen:
        flights.setdefault(_flight_letter(airman["formation"]), []).append(_companion(airman, flown))
    return tuple(OtherFlight(letter, tuple(flights[letter])) for letter in sorted(flights))


def _number(value: object) -> FieldValue[int]:
    return FieldValue.known(value) if type(value) is int else FieldValue.unavailable(_NOT_SUPPLIED)


def _date(date: object) -> str:
    return normalize_date(date if isinstance(date, str) else None)


def _moment(date: object, time: object) -> datetime | None:
    """The game clock, labelled UTC because the contract needs a zone; never converted."""
    day = _date(date)
    clock = normalize_time(time if isinstance(time, str) else None)
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=timezone.utc) if day and clock else None


def _day(date: object) -> FieldValue[datetime]:
    moment = _moment(date, "00:00")
    return FieldValue.known(moment) if moment else FieldValue.unavailable(_UNKNOWN)


def _imported_at(value: object) -> FieldValue[datetime]:
    """The import time, which the watchdog stores as the local time of this computer."""
    try:
        return FieldValue.known(datetime.fromisoformat(str(value)).astimezone(timezone.utc))
    except (ValueError, OverflowError, OSError):
        return FieldValue.unavailable(_UNKNOWN)


def _service(nation: object) -> FieldValue[str]:
    shown = NationService(nation if isinstance(nation, str) else "").presentation()
    return _text(shown.service_label or shown.nation_label)


def _envelope(state: ScreenState, observed_at: FieldValue[datetime], *, warnings: Sequence[WarningCode] = (),
              gaps: Sequence[str] = (), reason: SnapshotReason | None = None) -> SnapshotEnvelope:
    stored = state in {ScreenState.READY, ScreenState.EMPTY}
    return SnapshotEnvelope(
        state=state, reason=reason, observed_at=observed_at,
        # The import time is known; whether the game has moved on since is not.
        freshness=Freshness.UNKNOWN, freshness_policy=FieldValue.unavailable(_NOT_SUPPLIED),
        source_authority=(SourceAuthority.APPLICATION_RECORDS if stored else SourceAuthority.APPLICATION_QUERY),
        contract_version=CONTRACT,
        completeness=Completeness.PARTIAL if gaps else Completeness.COMPLETE,
        warnings=tuple(Warning(code) for code in warnings),
        unavailable_fields=tuple(FieldUnavailable(name, _UNKNOWN) for name in gaps),
        failure=SanitizedFailure(FailureCode.QUERY_FAILED) if state is ScreenState.ERROR else None,
    )


def _without_records(reason: SnapshotReason) -> SnapshotEnvelope:
    state = {
        SnapshotReason.CAREER_NOT_SELECTED: ScreenState.MISSING,
        SnapshotReason.SOURCE_MISSING: ScreenState.MISSING,
        SnapshotReason.QUERY_FAILED: ScreenState.ERROR,
    }.get(reason, ScreenState.STALE_OR_UNAVAILABLE)
    return _envelope(state, FieldValue.unavailable(_UNKNOWN), reason=reason)


def _claims_are_complete(pilot: Row, claims: Sequence[Row]) -> bool:
    """Whether the stored claim records cover every claim and victory the Dossier counts."""
    pending, victories = pilot["claimsCount"], pilot["killsCount"]
    return (isinstance(pending, int) and isinstance(victories, int) and len(claims) >= pending
            and sum(row["confirmed"] == 1 for row in claims) >= victories)


def _claim_counts(pilot: Row, missions: Sequence[Row], claims: Sequence[Row]
                  ) -> Mapping[object, tuple[FieldValue[int], FieldValue[int]]]:
    """Claims and confirmations by mission ID, from the stored claim records.

    Zero needs evidence. It is stated only while the records cover the Dossier counters,
    the mission itself reports no further claim, and no claim without a mission could
    belong to it. An undecided claim leaves the confirmations unknown.
    """
    unknown: FieldValue[int] = FieldValue.unavailable(_UNKNOWN)
    known = {row["id"] for row in missions}
    loose_days = {_date(row["date"]) for row in claims if row["missionId"] not in known}
    filed = Counter(row["missionId"] for row in claims)
    confirmed = Counter(row["missionId"] for row in claims if row["confirmed"] == 1)
    undecided = {row["missionId"] for row in claims if row["confirmed"] is None}
    complete = _claims_are_complete(pilot, claims)
    counts = {}
    for row in missions:
        mission, reported = row["id"], row["claimsCount"]
        if ("" in loose_days or _date(row["date"]) in loose_days
                or isinstance(reported, int) and reported > filed[mission]
                or not filed[mission] and not complete):
            counts[mission] = (unknown, unknown)
        else:
            counts[mission] = (FieldValue.known(filed[mission]),
                               unknown if mission in undecided else FieldValue.known(confirmed[mission]))
    return counts


def _undated(missions: Sequence[Row]) -> list[Row]:
    """Missions that the closed contract cannot order, because their date or time is unknown."""
    return [row for row in missions if _moment(row["date"], row["time"]) is None]


def _last_squadron(missions: Sequence[Row]) -> tuple[str, str, str]:
    """The last day with a flight that names its squadron, its time and that squadron.

    The squadron is empty when flights of that day name several and their times do not tell the last.
    Without every time the end of the day stands for it.
    """
    named = [(_date(row["date"]), _moment(row["date"], row["time"]), _text(row["squadron"]).value or "")
             for row in missions if _date(row["date"]) and _text(row["squadron"]).value]
    day = max((flown for flown, _, _ in named), default="")
    of_day = [(moment, unit) for flown, moment, unit in named if flown == day]
    times = [moment for moment, _ in of_day if moment is not None]
    clock = "24:00"
    if len(times) == len(of_day) and times:
        of_day = [flight for flight in of_day if flight[0] == max(times)]
        clock = f"{max(times):%H:%M}"
    units = {unit for _, unit in of_day}
    return day, clock, units.pop() if len(units) == 1 else ""


def _missions(owner: PilotId, pilot: Row, rows: Sequence[Row], claims: Sequence[Row]
              ) -> tuple[MissionSummary, ...]:
    """Every mission with a date and time, newest first."""
    counts = _claim_counts(pilot, rows, claims)
    shown = []
    for row in rows:
        moment = _moment(row["date"], row["time"])
        if moment is not None:
            shown.append((moment, MissionSummary(
                MissionId(str(row["id"])), owner, FieldValue.known(moment),
                _text(row["missionType"]), _text(row["result"]), *counts[row["id"]])))
    shown.sort(key=lambda dated: dated[1].mission_id.value)
    shown.sort(key=lambda dated: dated[0], reverse=True)
    return tuple(mission for _, mission in shown)


def _recent(missions: tuple[MissionSummary, ...], undated: Sequence[Row]) -> tuple[MissionSummary, ...]:
    """The newest missions, or none while an undated flight may be newer than all of them."""
    if missions and undated:
        newest = f"{missions[0].occurred_at.value:%Y-%m-%d}"
        if any(not _date(row["date"]) or _date(row["date"]) >= newest for row in undated):
            return ()
    return missions[:RECENT_MISSIONS]


def _identity(owner: PilotId, pilot: Row, slot: int | None) -> PilotIdentityView:
    nation = pilot["nation"]
    affiliation = NationService(nation if isinstance(nation, str) else "")
    return PilotIdentityView(
        owner, _text(pilot["name"]), _number(slot),
        (FieldValue.known(affiliation.presentation()) if affiliation.nation_raw
         else FieldValue.unavailable(_NOT_SUPPLIED)),
        FieldValue.unavailable(_NOT_SUPPLIED), _text(pilot["squadron"]), _text(pilot["status"]))


def _medals(member: Row) -> tuple[str, ...]:
    """The medals of a companion; a database not migrated yet lacks them."""
    return tuple(str(member.get("medals") or "").splitlines())


def _birth_place(member: Row) -> str:
    """Where he was born; the game's own list has TABs among the words."""
    return " ".join(str(member.get("evidenceLocation") or "").split())


def _member(row: Row, name: object, victories: object, own: bool = False,
            papers: PilotPapers | None = None, insignia: str = "") -> CareerMember:
    return CareerMember(
        own, _text(name).value or "", _text(row["rank"]).value or "", _text(row["status"]).value or "",
        _number(row["missions"]), _number(victories), _day(row["birthDate"]),
        _text(row.get("bio")).value or "", "" if own else str(row["id"]),
        not own and row.get("role") == OBSERVER, () if own else _medals(row), _birth_place(row), papers, insignia)


def _flight_minutes(pilot: Row, missions: Sequence[Row]) -> FieldValue[int]:
    """The sum of the mission durations, only while every flight of the career is stored.

    ``pilots.flminutes`` is not used: in the Dossier examined it held the seconds of the
    campaign clock, 28 for a career whose eight flights add up to 104 minutes.
    """
    return _minutes(missions) if pilot["missions"] == len(missions) else FieldValue.unavailable(_UNKNOWN)


def _minutes(missions: Sequence[Row]) -> FieldValue[int]:
    """The sum of these durations, unknown when one of them is."""
    minutes = [int(text) for text in (str(row["duration"] or "").strip() for row in missions)
               if text.isascii() and text.isdigit()]
    return FieldValue.known(sum(minutes)) if len(minutes) == len(missions) else FieldValue.unavailable(_UNKNOWN)


def _flight_groups(missions: Sequence[Row], column: str) -> tuple[FlightGroup, ...]:
    groups: dict[str, list[Row]] = {}
    for row in missions:
        groups.setdefault(_text(row[column]).value or "", []).append(row)
    return tuple(sorted((FlightGroup(name, len(rows), _minutes(rows)) for name, rows in groups.items()),
                        key=lambda group: (-group.missions, group.name)))


def _outcomes(pilot: Row, missions: Sequence[Row], claims: Sequence[Row]) -> ClaimOutcomes | None:
    """The claims by decision, or None while a counter reports claims that have no record."""
    reported = sum(row["claimsCount"] for row in missions if isinstance(row["claimsCount"], int))
    if not _claims_are_complete(pilot, claims) or reported > len(claims):
        return None
    decided = Counter(row["confirmed"] for row in claims)
    return ClaimOutcomes(decided[1], decided[0], len(claims) - decided[1] - decided[0])


def _claim_key(row: Row, day: str, clock: str) -> tuple[object, ...]:
    return (row[day], row[clock], *(_text(row.get(name)).value for name in ("aircraft", "enemyType", "account")))


def _answer_days(claims: Sequence[Row], confirmations: Sequence[Row]) -> dict[object, FieldValue[datetime]]:
    """The day of each confirmation by claim ID, when the pilot's log leaves no doubt about it.

    Claims of one mission with the same aircraft and the same words cannot be told apart, so they
    have a day only when all of them were confirmed on it.
    """
    days: dict[tuple[object, ...], list[object]] = {}
    for row in confirmations:
        days.setdefault(_claim_key(row, "missionDate", "missionTime"), []).append(row["date"])
    confirmed = {row["id"]: _claim_key(row, "date", "time") for row in claims if row["confirmed"] == 1}
    alike = Counter(confirmed.values())
    return {claim: _day(days[key][0]) for claim, key in confirmed.items()
            if key in days and len(days[key]) == alike[key] and len(set(days[key])) == 1}


def _statistics(owner: PilotId, pilot: Row, reader: CareerReader) -> PilotStatistics:
    # The Dossier counter leaves decided claims out, so only the claim records can be counted.
    claims = reader.claims(owner.value)
    return PilotStatistics(
        missions=_number(pilot["missions"]),
        flight_minutes=_flight_minutes(pilot, reader.missions(owner.value)),
        claims=(FieldValue.known(len(claims)) if _claims_are_complete(pilot, claims)
                else FieldValue.unavailable(_UNKNOWN)),
        confirmed_victories=_number(pilot["killsCount"]),
        skill=_number(pilot["skill"]), reputation=_number(pilot["reputation"]))


def _place(latitude: object, longitude: object) -> MapPlace | None:
    """The place that PilotLog writes in its own notation."""
    place = normalize_place(str(latitude or ""), str(longitude or ""))
    return MapPlace(*place) if place is not None else None


def _day_seen(pilot: Row, missions: Sequence[Row]) -> tuple[date | None, bool]:
    """The day on which the career stands, and whether its last flight states it."""
    flown = max((_date(row["date"]) for row in missions), default="")
    today = _date(pilot["startDate"])
    if flown and (pilot["status"] in DEAD or flown > today):
        return date.fromisoformat(flown), True
    return (date.fromisoformat(today) if today else None), False


def _memorial(pilot: Row, missions: Sequence[Row], medals: Sequence[Row]) -> Memorial | None:
    """The service of a pilot who died; None for any other status."""
    if pilot["status"] not in DEAD:
        return None
    flights = sorted((row for row in missions if _date(row["date"])),
                     key=lambda row: (_date(row["date"]), _moment(row["date"], row["time"]) is not None,
                                      str(_moment(row["date"], row["time"]))))
    last = flights[-1] if flights else None
    result = (_text(last["result"]).value or "").casefold() if last is not None else ""
    fell = result.endswith(_DEATH_RESULTS)
    complete = len(flights) == len(missions) == pilot["missions"]
    if not complete and not fell:
        last = None  # A flight that is missing, or has no date, may be the last one.
    nothing: FieldValue[datetime] = FieldValue.unavailable(_UNKNOWN)
    return Memorial(
        _text(pilot["name"]).value or "", _text(pilot["squadron"]).value or "",
        _day(pilot["birthDate"]), _day(flights[0]["date"]) if complete and flights else nothing,
        _day(last["date"]) if last is not None else nothing,
        fell,
        (_text(last["aircraft"]).value or "") if last is not None else "",
        _number(pilot["missions"]), _flight_minutes(pilot, missions), _number(pilot["killsCount"]),
        tuple(str(row["name"]) for row in medals if row["name"]))


def _papers(owner: PilotId, pilot: Row, written: Row | None, ranks: Sequence[Row],
            missions: Sequence[Row], records: Sequence[Row]) -> PilotPapers:
    joined, today = _date(pilot["enlisted"]), _day_seen(pilot, missions)[0]
    nation, enlisted = str(pilot["nation"] or ""), date.fromisoformat(joined) if joined else None
    rank = str(pilot["rank"] or "").strip()
    # Neither a promotion nor a transfer changes what he came with.
    first_rank = str((ranks[0]["rank"] if ranks else pilot["rank"]) or "")
    first = next((row for row in records if row["squadron"]), None)
    first_squadron = str((first["squadron"] if first else pilot["squadron"]) or "")
    # The game's file of a unit keeps one name, and the name of that day may say more: RNAS Yarmouth.
    unit = str((first["squadronName"] if first else "") or first_squadron)
    paper = suggested_document(nation, first_rank, enlisted, owner.value, unit) or Document("Pilot's certificate", "Awarded", "", "")
    born, age = _day(pilot["birthDate"]), None
    if born.value is not None and today is not None and pilot["status"] not in DEAD:
        years = today.year - born.value.year - ((today.month, today.day) < (born.value.month, born.value.day))
        age = years if 0 < years < 100 else None
    own = written or {"number": None, "date": None, "biography": ""}
    suggested = suggested_kingdom(nation, first_rank, first_squadron)
    chosen = str(own.get("kingdom") or "")  # A database that was not migrated yet has no such column.
    kingdom = chosen if suggested and chosen in (PRUSSIAN, BAVARIAN) else suggested
    # A suggestion fits the date that is shown, so it follows the one that the player wrote.
    number = paper.number_on(str(own["date"])) if own["date"] else paper.number
    return PilotPapers(
        born, _text(pilot["birthPlace"]).value or "", age, paper.name, paper.word,
        number if own["number"] is None else str(own["number"]),
        paper.date if own["date"] is None else str(own["date"]), number, paper.date, str(own["biography"]),
        _text(pilot["name"]).value or "", first_rank,
        starting_items(nation, first_rank, paper.name, enlisted, today, kingdom, unit), kingdom, suggested,
        rank, rank_insignia(nation, rank, today))


def _companion_papers(pilot: Row, member: Row, records: Sequence[Row], today: date | None) -> PilotPapers:
    """The badge and the paper of a companion. The game dates neither, so the date and the number stay blank."""
    joined, nation = _date(pilot["enlisted"]), str(pilot["nation"] or "")
    # Nobody knows when he came: he has what a pilot who came with the career's one would have.
    came = date.fromisoformat(joined) if joined else today
    rank, squadron = str(member["rank"] or ""), str(pilot["squadron"] or "")
    # Each name that the squadron of today has had: one that is of the RAF now may come from the RNAS.
    file = next((str(row["squadron"]) for row in reversed(records) if row["squadron"]), "")
    unit = " ".join([file, squadron, *(str(row["squadronName"]) for row in records if row["squadron"] == file and file)])
    paper = suggested_document(nation, rank, came, str(member["id"]), unit)
    items = starting_items(nation, rank, paper.name if paper else "", came, today,
                           suggested_kingdom(nation, rank, squadron), unit)
    return PilotPapers(
        _day(member["birthDate"]), _birth_place(member), None, items.paper_name,
        "", "", "", "", "", "", f"{member['fName'] or ''} {member['sName'] or ''}".strip(), items=items)


def _service_entries(rows: Sequence[Row]) -> list[ServiceEntry]:
    """What PilotSquads says about one squadron, oldest first."""
    entries = []
    for index, row in enumerate(rows):
        said, day = str(row["event"]), _day(row["date"])
        place = ", ".join(str(row[part]) for part in ("aerodrome", "region") if row[part])
        enlisted, aircraft = _ENLISTED.match(said), _ALLOCATED.match(said)
        if enlisted:
            rank = _STATED_RANK.search(said)
            entries.append(ServiceEntry(
                day, ServiceKind.POSTING, f"Enlisted as {rank[1].strip()}" if rank else "Enlisted", place))
        elif index == 0:
            known = aircraft or _WITHDRAWN.match(said) or not said
            entries.append(ServiceEntry(day, ServiceKind.POSTING, f"Joined {_squadron_title(row)}",
                                        place if known else said))
        if aircraft:
            entries.append(ServiceEntry(day, ServiceKind.AIRCRAFT, aircraft[1], "Your own machine"))
        elif index and said and not enlisted and not _WITHDRAWN.match(said):
            entries.append(ServiceEntry(day, ServiceKind.NOTE, said))
    return entries


def _squadron_title(row: Row) -> str:
    return str(row["squadronName"] or row["squadron"])


def _promotions(records: Sequence[Row], ranks: Sequence[Row]) -> list[tuple[str, ServiceEntry]]:
    """Each higher rank, on the first campaign day that states it; the game dates no promotion."""
    stated = [(str(row["date"]), rank[1].strip()) for row in records
              if (rank := _STATED_RANK.search(str(row["event"])))]
    stated += [(_date(row["date"]), str(row["rank"])) for row in ranks]
    stated.sort(key=lambda item: item[0])
    found = []
    for (_, before), (day, after) in zip(stated, stated[1:]):
        if is_promotion(before, after):
            found.append((day, ServiceEntry(_day(day), ServiceKind.PROMOTION, after, f"Before: {before}")))
    return found


def _by_posting(rows: Sequence[Row], starts: Sequence[tuple[str, str]]) -> list[FieldValue[int]]:
    """How many of these flights belong to each posting; unknown when one of them could be of two."""
    counts = [0] * len(starts)
    for row in rows:
        day, moment = _date(row["date"]), _moment(row["date"], row["time"])
        if not day or moment is None and any(day == start for start, _ in starts[1:]):
            return [FieldValue.unavailable(_UNKNOWN)] * len(starts)
        flown = (day, f"{moment:%H:%M}" if moment is not None else "")
        counts[max((index for index, start in enumerate(starts) if start <= flown), default=0)] += 1
    return [FieldValue.known(count) for count in counts]


def _service_record(pilot: Row, records: Sequence[Row], ranks: Sequence[Row], medals: Sequence[Row],
                    missions: Sequence[Row], claims: Sequence[Row]) -> ServiceRecord:
    memorial = _memorial(pilot, missions, medals)
    fell = memorial.last_flight if memorial is not None and memorial.fell_in_flight else None
    died = f"{fell.value:%Y-%m-%d}" if fell is not None and fell.value is not None else ""
    # The campaign goes on after the death, and the squadron with it.
    records = [row for row in records if not died or str(row["date"]) <= died]
    postings: list[list[Row]] = []
    for row in records:
        if not postings or postings[-1][-1]["squadron"] != row["squadron"]:
            postings.append([])
        postings[-1].append(row)
    named = [row for row in medals if row["name"]]
    undated = tuple(str(row["name"]) for row in named if not _date(row["date"]))
    if not postings:
        return ServiceRecord(FieldValue.unavailable(_UNKNOWN), _text(pilot["rank"]), 0, len(named), (), undated)
    starts = [(str(rows[0]["date"]), str(rows[0]["time"])) for rows in postings]
    entries = [[(str(entry.on.value or "")[:10], entry) for entry in _service_entries(rows)] for rows in postings]

    def place(day: str, entry: ServiceEntry) -> None:
        entries[max((index for index, start in enumerate(starts) if start[0] <= day), default=0)].append((day, entry))

    for day, entry in _promotions(records, ranks):
        if not died or day <= died:
            place(day, entry)
    for row in named:
        if day := _date(row["date"]):
            place(day, ServiceEntry(_day(day), ServiceKind.DECORATION, str(row["name"])))
    for listed in entries:
        listed.sort(key=lambda dated: dated[0])
    if memorial is not None:
        # The result of the flight that reports the death, not of an earlier one of that day.
        results = [str(row["result"] or "").strip().casefold() for row in missions if _date(row["date"]) == died]
        killed = any(result == "kia" or result.startswith("shot down") and result.endswith(_DEATH_RESULTS)
                     for result in results)
        end = ServiceEntry(fell if fell is not None else FieldValue.unavailable(_UNKNOWN), ServiceKind.END,
                           "Killed in action" if killed else "Died in the line of duty" if died else "Died")
        after = [dated for dated in entries[-1] if died and dated[0] > died]  # A medal given to the fallen.
        entries[-1] = [dated for dated in entries[-1] if dated not in after] + [(died, end), *after]

    alone = len(postings) == 1
    flown = ([_number(pilot["missions"])] if alone
             else _by_posting(missions, starts) if pilot["missions"] == len(missions)
             else [FieldValue.unavailable(_UNKNOWN)] * len(postings))
    won = ([_number(pilot["killsCount"])] if alone
           else _by_posting([row for row in claims if row["confirmed"] == 1], starts)
           if _claims_are_complete(pilot, claims) else [FieldValue.unavailable(_UNKNOWN)] * len(postings))
    serving = memorial is None and normalize_status(_text(pilot["status"]).value) not in _SERVICE_ENDED
    shown = []
    for index, rows in enumerate(postings):
        final = index == len(postings) - 1
        base = ", ".join(str(rows[-1][part]) for part in ("aerodrome", "region") if rows[-1][part])
        shown.append(ServicePosting(
            _squadron_title(rows[-1]), _text(base), _day(rows[0]["date"]),
            fell if final else _day(postings[index + 1][0]["date"]), final and serving,
            flown[index], won[index], tuple(entry for _, entry in entries[index])))
    return ServiceRecord(
        _day(records[0]["date"]), _text(pilot["rank"]),
        len({row["squadron"] for row in records}), len(named), tuple(reversed(shown)), undated)


class CareerQueries:
    """Screen snapshots of one database, for one explicit career at a time."""

    def __init__(self, connect: Connect) -> None:
        self._connect = connect
        self._stories: dict[PilotId, tuple[object, CareerStory]] = {}  # A long one takes time to read.

    def _read(self, read: Read[Result]) -> Result:
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")  # One generation, even while the watchdog writes.
            return read(CareerReader(connection))

    def _snapshot(self, owner: PilotId | None, build: Callable[[CareerReader, PilotId, Row], Result],
                  bare: Callable[[SnapshotEnvelope], Result]) -> Result:
        """Build from the stored career, or say in the contract's words why that is impossible."""
        if owner is None:
            return bare(_without_records(SnapshotReason.CAREER_NOT_SELECTED))

        def read(reader: CareerReader) -> Result:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return bare(_without_records(SnapshotReason.SOURCE_MISSING))
            return build(reader, owner, pilot)

        try:
            return self._read(read)
        except FileNotFoundError:
            return bare(_without_records(SnapshotReason.SOURCE_UNAVAILABLE))
        except (sqlite3.Error, ValueError, TypeError):
            return bare(_without_records(SnapshotReason.QUERY_FAILED))

    def careers(self) -> tuple[StoredCareer, ...]:
        """Every stored career, by name and slot. Raises when the database cannot be read."""
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            pilots = {str(row["id"]): row for row in CareerReader(connection).pilots()}
            return tuple(
                StoredCareer(PilotId(career.pilot_id), _text(pilots[career.pilot_id]["name"]),
                             _number(career.slot), _service(pilots[career.pilot_id]["nation"]),
                             _text(pilots[career.pilot_id]["squadron"]))
                for career in list_careers(connection))

    def operations(self, owner: PilotId | None) -> OperationsSnapshot:
        def build(reader: CareerReader, career: PilotId, pilot: Row) -> OperationsSnapshot:
            rows = reader.missions(career.value)
            undated = _undated(rows)
            missions = _missions(career, pilot, rows, reader.claims(career.value))
            return OperationsSnapshot(
                _envelope(ScreenState.READY, _imported_at(pilot["last_updated"]),
                          warnings=[WarningCode.PARTIAL_RECORD] if undated else ()),
                career, _identity(career, pilot, reader.slot(career.value)), _statistics(career, pilot, reader),
                _recent(missions, undated), _ORDER)

        return self._snapshot(owner, build, lambda envelope: OperationsSnapshot(
            envelope, owner, None, None, (), _ORDER))

    def dossier(self, owner: PilotId | None) -> PilotDossierSnapshot:
        def build(reader: CareerReader, career: PilotId, pilot: Row) -> PilotDossierSnapshot:
            return PilotDossierSnapshot(
                _envelope(ScreenState.READY, _imported_at(pilot["last_updated"])), career,
                _identity(career, pilot, reader.slot(career.value)), _statistics(career, pilot, reader))

        return self._snapshot(owner, build, lambda envelope: PilotDossierSnapshot(
            envelope, owner, None, None))

    def missions(self, owner: PilotId | None) -> MissionsSnapshot:
        def build(reader: CareerReader, career: PilotId, pilot: Row) -> MissionsSnapshot:
            rows = reader.missions(career.value)
            incomplete = bool(_undated(rows))
            missions = _missions(career, pilot, rows, reader.claims(career.value))
            if incomplete and not missions:
                return bare(_without_records(SnapshotReason.SOURCE_UNSUPPORTED))
            return MissionsSnapshot(
                _envelope(ScreenState.READY if missions else ScreenState.EMPTY,
                          _imported_at(pilot["last_updated"]),
                          warnings=[WarningCode.PARTIAL_RECORD] if incomplete else (),
                          gaps=["missions.occurred_at"] if incomplete else ()),
                career, missions, None, _ORDER)

        def bare(envelope: SnapshotEnvelope) -> MissionsSnapshot:
            return MissionsSnapshot(envelope, owner, (), None, _ORDER)

        return self._snapshot(owner, build, bare)

    def diary(self, owner: PilotId | None) -> WarDiarySnapshot:
        def build(reader: CareerReader, career: PilotId, pilot: Row) -> WarDiarySnapshot:
            entries = []
            for row in reader.diary(career.value):
                moment = _moment(row["entry_date"], row["mission_time"]) or _moment(row["entry_date"], "00:00")
                entries.append(DiaryEntryView(
                    DiaryEntryId(str(row["id"])), career,
                    (FieldValue.known(MissionId(str(row["missionId"]))) if row["missionId"]
                     else FieldValue.unavailable(_NOT_SUPPLIED)),
                    FieldValue.known(moment) if moment else FieldValue.unavailable(_UNKNOWN),
                    _text(row["narrative"])))
            return WarDiarySnapshot(
                _envelope(ScreenState.READY if entries else ScreenState.EMPTY,
                          _imported_at(pilot["last_updated"])), career, tuple(entries))

        return self._snapshot(owner, build, lambda envelope: WarDiarySnapshot(envelope, owner, ()))

    def squadron(self, owner: PilotId | None) -> SquadronSnapshot:
        def build(reader: CareerReader, career: PilotId, pilot: Row) -> SquadronSnapshot:
            members = tuple(
                SquadronMemberView(
                    SquadronMemberId(str(row["id"])), career,
                    _text(" ".join(str(row[part]).strip() for part in ("rank", "fName", "sName") if row[part])),
                    FieldValue.unavailable(_NOT_SUPPLIED), FieldValue.unavailable(_NOT_SUPPLIED))
                for row in reader.members(career.value))
            partial = bool(members) and reader.roster_is_partial(career.value)
            return SquadronSnapshot(
                _envelope(ScreenState.READY if members else ScreenState.EMPTY,
                          _imported_at(pilot["last_updated"]),
                          warnings=[WarningCode.PARTIAL_RECORD] if partial else ()),
                career, None,
                SquadronIdentityView(FieldValue.unavailable(_NOT_SUPPLIED), _text(pilot["squadron"])),
                members, None)

        return self._snapshot(owner, build, lambda envelope: SquadronSnapshot(
            envelope, owner, None, None, (), None))

    def notes(self, owner: PilotId) -> CareerNotes:
        """Facts beside the screens; one that cannot be read never hides the others."""
        def decorations(reader: CareerReader) -> tuple[Decoration, ...]:
            return tuple(Decoration(str(row["name"]), _day(row["date"]))
                         for row in reader.decorations(owner.value) if row["name"])

        def members(reader: CareerReader) -> tuple[CareerMember, ...]:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return ()
            today, records = _day_seen(pilot, reader.missions(owner.value))[0], reader.service_records(owner.value)
            nation = str(pilot["nation"] or "")
            return (_member(pilot, pilot["name"], pilot["killsCount"], own=True,
                            insignia=rank_insignia(nation, str(pilot["rank"] or ""), today)), *(
                # The Dossier's victory count of a companion is not stored.
                _member(row, f"{row['fName'] or ''} {row['sName'] or ''}", None,
                        # Without a role, nobody knows yet in which seat he flies.
                        papers=_companion_papers(pilot, row, records, today) if row.get("role") == "" else None,
                        insignia=rank_insignia(nation, str(row["rank"] or ""), today))
                for row in reader.members(owner.value)))

        def undated(reader: CareerReader) -> int:
            return len(_undated(reader.missions(owner.value)))

        return CareerNotes(self._fact(decorations), self._fact(members), self._fact(undated))

    def figures(self, owner: PilotId) -> CareerFigures | None:
        """The recorded flights and claims in groups; None when they cannot be read."""
        def read(reader: CareerReader) -> CareerFigures | None:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return None
            missions, claims = reader.missions(owner.value), reader.claims(owner.value)
            results = Counter(_text(row["result"]).value or "" for row in missions)
            return CareerFigures(
                len(missions), _number(pilot["missions"]),
                _flight_groups(missions, "aircraft"), _flight_groups(missions, "missionType"),
                tuple(sorted(results.items(), key=lambda result: (-result[1], result[0]))),
                _outcomes(pilot, missions, claims))

        return self._fact(read)

    def flights(self) -> dict[MissionId, PilotId] | None:
        """Whose every stored mission is; None when the database does not answer."""
        return self._fact(lambda reader: {
            MissionId(str(row["id"])): PilotId(str(row["pilotId"])) for row in reader.flights()})

    def mission_report(self, owner: PilotId, mission: MissionId) -> MissionReport | None:
        """One recorded flight of this career; None when it cannot be read."""
        def read(reader: CareerReader) -> MissionReport | None:
            row = reader.mission(owner.value, mission.value)
            if row is None:
                return None
            decisions: dict[object, bool] = {1: True, 0: False}
            plan = next(iter(reader.mission_plan(mission.value)), {"orders": None, "weather": None})
            companions = reader.mission_companions(mission.value)
            others = reader.mission_other_airmen(mission.value)
            told = next(iter([*companions, *others]), plan)
            return MissionReport(
                _text(row.get("targetName")), _text(row.get("targetType")).value or "",
                _text(row.get("aerodrome")), _text(row["sector"]).value or "",
                _minutes([row]), _text(row["aircraft"]), _text(row["squadron"]),
                row["damageReceived"] == 1,
                # The simulator separates and ends its sentences with the mark of its own fields.
                tuple(part.strip() for line in (_text(row["notes"]).value or "").splitlines()
                      for part in line.split(";") if part.strip()),
                tuple(MissionClaim(_text(claim["enemyType"]), decisions.get(claim["confirmed"]))
                      for claim in reader.mission_claims(owner.value, mission.value)),
                tuple(_companion(airman, row["aircraft"]) for airman in companions),
                _text(plan["orders"]).value or "", _text(plan["weather"]).value or "",
                tuple(PlannedPoint(str(point["kind"]), _number(point["altitude"]).value,
                                   _number(point["minutes"]).value)
                      for point in reader.mission_route(mission.value)),
                _flight_letter(told.get("squadron")), _other_flights(others, row["aircraft"]))

        return self._fact(read)

    def flight_minutes(self, owner: PilotId) -> dict[MissionId, FieldValue[int]]:
        """The duration of each recorded flight; empty when they cannot be read."""
        return self._fact(lambda reader: {
            MissionId(str(row["id"])): _minutes([row]) for row in reader.missions(owner.value)}) or {}

    def days_flown(self, owner: PilotId) -> tuple[set[date], set[date]]:
        """The days of the flights that the log lists, then every day with a flight; empty when not all are known."""
        def read(reader: CareerReader) -> tuple[set[date], set[date]]:
            missions = reader.missions(owner.value)
            days = {_date(row["date"]) for row in missions}
            if "" in days:
                return set(), set()
            moments = [_moment(row["date"], row["time"]) for row in missions]
            return ({moment.date() for moment in moments if moment is not None},
                    {date.fromisoformat(day) for day in days})

        return self._fact(read) or (set(), set())

    def days_of_service(self, owner: PilotId) -> tuple[date | None, date | None]:
        """From the enlistment to the last day that is over, which only a pilot fit to fly has.

        Unknown while the Dossier counts more missions than are stored: one of them may be on those days.
        """
        def read(reader: CareerReader) -> tuple[date | None, date | None]:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return None, None
            stated = pilot["missions"]
            if isinstance(stated, int) and stated > len(reader.missions(owner.value)):
                return None, None
            enlisted, today = _date(pilot["enlisted"]), _date(pilot["startDate"])
            fit = str(pilot["status"] or "").strip().casefold() in _FIT_TO_FLY
            # The campaign stands on a day whose flight is still to be decided.
            return (date.fromisoformat(enlisted) if enlisted else None,
                    date.fromisoformat(today) - timedelta(days=1) if today and fit else None)

        return self._fact(read) or (None, None)

    def leaves(self, owner: PilotId) -> tuple[DaysWithoutFlying, ...]:
        """The leaves of the pilot, oldest first."""
        def read(reader: CareerReader) -> tuple[DaysWithoutFlying, ...]:
            postings = reader.service_records(owner.value)
            # The count behind a leave may also start again when the pilot joins another squadron.
            moved = {_date(after["date"]) for before, after in zip(postings, postings[1:])
                     if before["squadron"] != after["squadron"]}
            flown = {_date(row["date"]) for row in reader.missions(owner.value)}
            found = []
            for row in reader.leaves(owner.value):
                if row["firstDay"] in moved:
                    continue
                first = date.fromisoformat(str(row["firstDay"]))
                back = date.fromisoformat(str(row["back"])) if row["back"] else None
                # He may fly before he leaves, and the shortest leave lasts two days.
                away = (first + timedelta(days=n) for n in range(1, (back - first).days if back else 2))
                if any(day.isoformat() in flown for day in away):
                    continue
                found.append(DaysWithoutFlying(
                    first, back - timedelta(days=1) if back else first, on_leave=True, back=back))
            return tuple(found)

        return self._fact(read) or ()

    def campaign_map(self, owner: PilotId) -> CampaignMap | None:
        """The flights with the place of their target; None when they cannot be read."""
        def read(reader: CareerReader) -> CampaignMap:
            rows = [row for row in reader.mission_places(owner.value)
                    if _moment(row["date"], row["time"]) is not None]
            routed = reader.routed_flights()
            flights = []
            for row in rows:
                place = _place(row.get("targetLatitude"), row.get("targetLongitude"))
                if place is None:
                    continue
                route = (reader.mission_route(str(row["id"])) if (row["date"], row["time"]) in routed else [])
                flights.append(MapFlight(
                    MissionId(str(row["id"])), date.fromisoformat(_date(row["date"])),
                    _text(row.get("targetName")), place, _minutes([row]),
                    _text(row.get("aerodrome")).value or "", _text(row["sector"]).value or "",
                    tuple(MapPlace(point["latitude"], point["longitude"]) for point in route
                          if isinstance(point["latitude"], float) and isinstance(point["longitude"], float))))
            return CampaignMap(tuple(flights), len(rows))

        return self._fact(read)

    def claims_book(self, owner: PilotId) -> ClaimsBook | None:
        """Every recorded claim of this career, newest first; None when they cannot be read."""
        def read(reader: CareerReader) -> ClaimsBook | None:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return None
            rows = reader.claim_records(owner.value)
            answers = _answer_days(rows, reader.claim_confirmations(owner.value))
            listed = {row["id"] for row in reader.missions(owner.value)
                      if _moment(row["date"], row["time"]) is not None}
            decisions: dict[object, bool] = {1: True, 0: False}
            unknown: FieldValue[datetime] = FieldValue.unavailable(_UNKNOWN)
            claims = []
            for row in rows:
                moment = _moment(row["date"], row["time"])
                claims.append(ClaimRecord(
                    str(row["id"]), FieldValue.known(moment) if moment is not None else _day(row["date"]),
                    _text(row["enemyType"]), decisions.get(row["confirmed"]), answers.get(row["id"], unknown),
                    # Until schema 3.12 this column named the enemy of a PilotClaims record.
                    _text(row["witnesses"] if "enemyUnit" in row or not is_pilot_claims(row["source_file"])
                          else None), _text(row.get("aircraft")), _text(row.get("sector")),
                    _text(row.get("enemyUnit")), _text(row.get("account")),
                    MissionId(str(row["missionId"])) if row["missionId"] in listed else None,
                    timed=moment is not None))
            claims.sort(key=lambda claim: str(claim.claimed_at.value or ""), reverse=True)
            return ClaimsBook(tuple(claims), _claims_are_complete(pilot, rows))

        return self._fact(read)

    def mission_records(self, owner: PilotId) -> object:
        """All that the mission reports of a career are made of, only to notice a change."""
        return self._fact(lambda reader: reader.mission_records(owner.value))

    def memorial(self, owner: PilotId) -> Memorial | None:
        """The service of a pilot who died; None for any other status."""
        def read(reader: CareerReader) -> Memorial | None:
            pilot = reader.pilot(owner.value)
            return None if pilot is None else _memorial(
                pilot, reader.missions(owner.value), reader.decorations(owner.value))

        return self._fact(read)

    def papers(self, owner: PilotId) -> PilotPapers | None:
        """The birth, the document and the biography of this pilot; None when they cannot be read."""
        def read(reader: CareerReader) -> PilotPapers | None:
            pilot = reader.pilot(owner.value)
            return None if pilot is None else _papers(
                owner, pilot, reader.papers(owner.value), reader.ranks(owner.value), reader.missions(owner.value),
                reader.service_records(owner.value))

        return self._fact(read)

    def service_record(self, owner: PilotId) -> ServiceRecord | None:
        """The squadrons of this career and what happened in each; None when they cannot be read."""
        def read(reader: CareerReader) -> ServiceRecord | None:
            pilot = reader.pilot(owner.value)
            return None if pilot is None else _service_record(
                pilot, reader.service_records(owner.value), reader.ranks(owner.value),
                reader.decorations(owner.value), reader.missions(owner.value), reader.claims(owner.value))

        return self._fact(read)

    def story(self, owner: PilotId) -> CareerStory | None:
        """The social RPG of this career; None when the database has no place for one."""
        def read(reader: CareerReader) -> CareerStory | None:
            key = story_key(reader, owner)
            known = self._stories.get(owner)
            if key is not None and known is not None and known[0] == key:
                return known[1]
            told = story(reader, owner)
            if key is not None and told is not None:
                self._stories[owner] = key, told
            return told

        try:
            return self._read(read)
        except (sqlite3.Error, FileNotFoundError, LookupError, StopIteration, TypeError, ValueError) as error:
            # Its values could hold a simulated number, so only the kind of error is written.
            log.warning("the squadron story could not be read: %s", type(error).__name__)
            return CareerStory(owner, StoryState.UNREADABLE)

    def squadron_day(self, owner: PilotId) -> tuple[str, date, str] | None:
        """The squadron of the career, the day it is seen on and the name of its file in the game.

        PilotLog and the service record write that name; the later of the two counts, so a pilot who
        has not flown yet, or not since a transfer, has one too.

        The day is the last flight of a pilot who died, whose campaign clock may run on, or else the
        current campaign date. Some files of the game leave that date behind the last flight, and the
        squadron with it, so the flight then states both.
        """
        def read(reader: CareerReader) -> tuple[str, date, str] | None:
            pilot = reader.pilot(owner.value)
            name = _text(pilot["squadron"]).value if pilot is not None else None
            if pilot is None or name is None:
                return None
            missions = reader.missions(owner.value)
            stated, clock, unit = _last_squadron(missions)
            day, flown = _day_seen(pilot, missions)
            if day is None:
                return None
            served = [(since, normalize_time(str(row["time"] or "")) or "", posting) for row in reader.service_records(owner.value)
                      if "" < (since := _date(row["date"])) <= day.isoformat()
                      and (posting := _text(row["squadron"]).value)]
            since, at, posted = served[-1] if served else ("", "", "")
            if (stated, clock) < (since, at):
                return posted, day, posted
            if unit and flown and stated == day.isoformat():
                return unit, day, unit
            return name, day, unit

        return self._fact(read)

    def ace_pilot(self, owner: PilotId) -> AcePilot | None:
        """The pilot as compared with the aces, on the day of `squadron_day`."""
        def read(reader: CareerReader) -> AcePilot | None:
            pilot = reader.pilot(owner.value)
            day = _day_seen(pilot, reader.missions(owner.value))[0] if pilot is not None else None
            if pilot is None or day is None:
                return None
            return AcePilot(_text(pilot["name"]).value or "Your pilot", _text(pilot["rank"]).value or "",
                            str(pilot["nation"] or ""), _number(pilot["killsCount"]).value, day, pilot["status"] in DEAD)

        return self._fact(read)

    def fallen_companions(self, owner: PilotId) -> tuple[FallenAirman, ...]:
        """The companions who died in this campaign, on the day that the Dossier first said so."""
        def read(reader: CareerReader) -> tuple[FallenAirman, ...]:
            stated: dict[str, object] = {}
            for row in reader.companion_statuses(owner.value):
                if status_group(_text(row["status"]).value) == "killed":
                    stated.setdefault(str(row["wingmanId"]), row["date"])
            # Until version 3.19 the stored day could be that of an earlier flight.
            return tuple(
                FallenAirman(name, _text(row["rank"]).value or "", "", None, date.fromisoformat(day))
                for row in reader.companion_deaths(owner.value)
                if (day := _date(stated.get(str(row["id"]), row["date"]))) and (name := f"{row['fName'] or ''} {row['sName'] or ''}".strip()))

        return self._fact(read) or ()

    def picture_keys(self, owner: PilotId) -> tuple[str, str, tuple[str, ...]] | None:
        """What names the pictures in the game: nation, photo number, and the medals of the pilot and his companions."""
        def read(reader: CareerReader) -> tuple[str, str, tuple[str, ...]] | None:
            pilot = reader.pilot(owner.value)
            if pilot is None:
                return None
            medals = [str(row["name"]) for row in reader.decorations(owner.value) if row["name"]]
            try:
                medals += [name for member in reader.members(owner.value) for name in _medals(member)]
            except (sqlite3.Error, ValueError):
                pass  # An invalid roster does not take away the pilot's own photo and medals.
            return str(pilot["nation"] or ""), str(pilot["photo"] or ""), tuple(dict.fromkeys(medals))

        return self._fact(read)

    def _fact(self, read: Read[Result]) -> Result | None:
        try:
            return self._read(read)
        except (sqlite3.Error, FileNotFoundError, ValueError):
            return None

    def status(self) -> SystemStatusSnapshot:
        def read(reader: CareerReader) -> SystemStatusSnapshot:
            pilots = reader.pilots()
            imported = [moment.value for moment in (_imported_at(row["last_updated"]) for row in pilots)
                        if moment.value is not None]
            count = f"{len(pilots)} {'career' if len(pilots) == 1 else 'careers'} stored."
            return SystemStatusSnapshot(
                _envelope(ScreenState.READY, FieldValue.known(max(imported)) if imported
                          else FieldValue.unavailable(_UNKNOWN)), FieldValue.known(count), ())

        try:
            return self._read(read)
        except FileNotFoundError:
            reason = SnapshotReason.SOURCE_UNAVAILABLE
        except (sqlite3.Error, ValueError):
            reason = SnapshotReason.QUERY_FAILED
        return SystemStatusSnapshot(_without_records(reason), None, ())
