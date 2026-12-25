"""Stored facts shown beside the closed ``ui_contracts`` screens, which have no field for them."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from .ui_contracts import FieldValue, MissionId


@dataclass(frozen=True)
class Decoration:
    name: str
    awarded_on: FieldValue[datetime]


@dataclass(frozen=True)
class CareerMember:
    """The career's own pilot, or a companion that its Dossier details."""

    is_own_pilot: bool
    name: str
    rank: str
    status: str
    missions: FieldValue[int]
    confirmed_victories: FieldValue[int]
    born_on: FieldValue[datetime]
    biography: str


@dataclass(frozen=True)
class CareerNotes:
    """Each fact is None when it could not be read."""

    decorations: tuple[Decoration, ...] | None
    members: tuple[CareerMember, ...] | None
    undated_missions: int | None


@dataclass(frozen=True)
class FlightGroup:
    """The recorded flights that share an aircraft or a type of mission."""

    name: str  # Empty when the flights do not state it.
    missions: int
    minutes: FieldValue[int]


@dataclass(frozen=True)
class ClaimOutcomes:
    confirmed: int
    rejected: int
    undecided: int


@dataclass(frozen=True)
class CareerFigures:
    """The recorded flights and claims of one career, counted in groups, largest first."""

    recorded: int
    flown: FieldValue[int]  # The Dossier's own count, which may be ahead of the recorded flights.
    aircraft: tuple[FlightGroup, ...]
    mission_types: tuple[FlightGroup, ...]
    results: tuple[tuple[str, int], ...]
    claims: ClaimOutcomes | None  # None while a counter reports claims that have no record.


@dataclass(frozen=True)
class Memorial:
    """What the record of a pilot who died says about the life and the service."""

    name: str
    squadron: str
    born_on: FieldValue[datetime]
    first_flight: FieldValue[datetime]
    last_flight: FieldValue[datetime]
    fell_in_flight: bool  # The last recorded flight itself reports the death.
    aircraft: str  # Of the last flight.
    missions: FieldValue[int]
    flight_minutes: FieldValue[int]
    confirmed_victories: FieldValue[int]
    decorations: tuple[str, ...]


@dataclass(frozen=True)
class MissionClaim:
    enemy: FieldValue[str]
    confirmed: bool | None  # None without a readable decision.


@dataclass(frozen=True)
class ClaimRecord:
    """One victory that the pilot claimed, and what headquarters answered."""

    claim_id: str
    claimed_at: FieldValue[datetime]
    enemy: FieldValue[str]
    confirmed: bool | None  # None without a readable decision.
    answered_on: FieldValue[datetime]  # The game dates only the confirmations.
    witness: FieldValue[str]
    aircraft: FieldValue[str]
    region: FieldValue[str]
    enemy_unit: FieldValue[str]
    account: FieldValue[str]  # The player's own words.
    mission_id: MissionId | None  # None when the mission log cannot show the flight.
    timed: bool = True  # False when only the day of the claim is recorded.


@dataclass(frozen=True)
class ClaimsBook:
    claims: tuple[ClaimRecord, ...]  # Newest first.
    complete: bool  # Whether the records cover the counters of the Dossier.


@dataclass(frozen=True)
class Companion:
    """Another airman of the pilot's formation on one flight."""

    name: FieldValue[str]
    aircraft: FieldValue[str]


@dataclass(frozen=True)
class PlannedPoint:
    """One point of the route planned before the flight."""

    kind: str  # The simulator's own word.
    altitude: int | None  # Metres.
    minutes: int | None  # How long the patrol stays there.


@dataclass(frozen=True)
class MissionReport:
    """What the record of one flight says beyond its line in the mission log."""

    target: FieldValue[str]
    target_type: str  # The simulator's own word, empty when it gives none.
    aerodrome: FieldValue[str]
    sector: str
    minutes: FieldValue[int]
    aircraft: FieldValue[str]
    squadron: FieldValue[str]
    aircraft_damaged: bool
    paragraphs: tuple[str, ...]  # The simulator's own text.
    claims: tuple[MissionClaim, ...]
    companions: tuple[Companion, ...] = ()  # Empty also when the game's file of that flight was not read.
    orders: str = ""
    weather: str = ""
    route: tuple[PlannedPoint, ...] = ()


@dataclass(frozen=True)
class DossierPictures:
    """What the installed game shows for this pilot; anything without a certain match is left out."""

    photo: bytes | None
    medals: Mapping[str, bytes]  # By the name of the decoration.
    cards: frozenset[str] = frozenset()  # Names of the decorations that have an information card.


class CampaignFeed(Enum):
    """Where the careers on screen come from while the window is open."""

    CLOSED = "closed"  # A database that this program does not fill.
    READING = "reading"  # First reading of the campaign files.
    WATCHING = "watching"  # Everything read; new flights arrive by themselves.
    RETRYING = "retrying"  # The files cannot be read now; the next attempt comes by itself.
    FAILED = "failed"  # The database cannot be written; only a new start helps.


class SquadronGap(Enum):
    """Why no squadron period can be shown."""

    NO_GAME_FOLDER = "no-game-folder"
    NO_SQUADRON_OR_DATE = "no-squadron-or-date"
    UNREADABLE = "unreadable"
    NO_PERIOD = "no-period"


@dataclass(frozen=True)
class HistoricalPilot:
    """A pilot of the simulator's own files, as known on the day the squadron is seen."""

    identifier: str
    name: str
    rank: str  # The one of that day when the files date it, otherwise the one for the whole war.
    victories: int | None  # None when no dated list of victories can be read.
    photo: bytes | None
    biography: tuple[str, ...]  # Paragraphs, about the whole life.


@dataclass(frozen=True)
class SquadronPeriod:
    """What the simulator itself records about a squadron between two dates, in any campaign."""

    name: str
    seen_on: date
    starts_on: date
    ends_on: date
    base: str
    sector: str
    aircraft: tuple[str, ...]
    role: str
    quality: str
    supplies: str
    personnel: str
    pilots: tuple[HistoricalPilot, ...]
    unnamed_pilots: int
    emblem: bytes | None
