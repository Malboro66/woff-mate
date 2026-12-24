"""Stored facts shown beside the closed ``ui_contracts`` screens, which have no field for them."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from .ui_contracts import FieldValue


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
