#!/usr/bin/env python3
"""
Modelos de Dados (models.py)
══════════════════════════════════════════════════════════════════
"""

import hashlib
import ntpath
import uuid
from dataclasses import dataclass, field

from .nation import NationCode, NationService, NationState, ServiceCode


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def stable_source_record_key(
    record_kind: str,
    source_name: str,
    source_position: int,
) -> str:
    """Return a privacy-safe identity for one stable source record position."""
    kind = str(record_kind or "").strip().casefold()
    filename = ntpath.basename(str(source_name or "").replace("/", "\\")).casefold()
    if not kind or not filename:
        raise ValueError("record kind and source filename are required")
    if (
        not isinstance(source_position, int)
        or isinstance(source_position, bool)
        or source_position < 1
    ):
        raise ValueError("source position must be a positive integer")
    source_payload = f"{kind}\0{filename}".encode()
    source_digest = hashlib.sha256(source_payload).hexdigest()
    record_payload = source_payload + f"\0{source_position}".encode("ascii")
    record_digest = hashlib.sha256(record_payload).hexdigest()
    return f"source-v1:{source_digest}:{record_digest}"

@dataclass
class WoFFPilot:
    """Representa os dados de um piloto na campanha."""
    id:           str = field(default_factory=_uid)
    name:         str = ""
    fName:        str = ""
    sName:        str = ""
    # Deprecated name retained for storage/constructor compatibility. This is
    # source evidence, not an identity. Rules consume the properties below.
    nation:       str = ""
    rank:         str = ""
    squadron:     str = ""
    aircraft:     str = ""
    aerodrome:    str = ""
    sector:       str = ""
    startDate:    str = ""
    enlisted:     str = ""
    # ``None`` means that this source did not provide pilot status.  A real
    # ``Active`` value remains distinct and writable when supplied by an
    # authoritative source.
    status:       str | None = None
    # Transient: the words of the Dossier's own status field, also when they
    # are not in the list that ``status`` accepts. Kept only in its history.
    statedStatus: str | None = None
    # Transient too: the day the last leave began, and the squadron as the
    # simulator's own log names it.
    leaveStarted: str = ""
    unit:         str = ""
    notes:        str = ""
    photo:        str = ""

    # Estatísticas extraídas do Dossier
    birthDate:    str = ""
    birthPlace:   str = ""
    # ``None`` means that a partial source did not provide the statistic.
    # Integer zero remains an authoritative value supplied by the Dossier.
    missions:     int | None = None
    flminutes:    int | None = None
    claimsCount:  int | None = None
    killsCount:   int | None = None
    skill:        int | None = None
    reputation:   int | None = None

    # Source metadata may be absent; missing is not a writable empty string.
    source_file:  str | None = None
    last_updated: str | None = None

    @property
    def affiliation(self) -> NationService:
        return NationService(self.nation)

    @property
    def nation_code(self) -> NationCode | None:
        return self.affiliation.nation_code

    @property
    def service_code(self) -> ServiceCode | None:
        return self.affiliation.service_code

    @property
    def nation_raw(self) -> str:
        return self.affiliation.nation_raw

    @property
    def nation_state(self) -> NationState:
        return self.affiliation.nation_state

@dataclass
class WoFFMission:
    id:             str  = field(default_factory=_uid)
    pilotId:        str  = ""
    date:           str  = ""
    time:           str  = "" # ADICIONADO: Para deduplicação correta
    missionType:    str  = ""
    aircraft:       str  = ""
    duration:       str  = ""
    altitude:       str  = ""
    sector:         str  = ""
    squadron:       str  = ""
    weather:        str  = ""
    enemyContacts:  int  = 0
    claimsCount:    int  = 0
    result:         str  = ""
    damageReceived: bool = False
    woundsReceived: bool = False
    notes:          str  = ""
    source_file:    str  = ""
    aerodrome:      str  = ""  # Where the flight took off.
    targetType:     str  = ""  # The simulator's own word, such as "railyards".
    targetName:     str  = ""
    # In the notation of the simulator, such as "N49*53'43.7182"; both or neither.
    targetLatitude: str  = ""
    targetLongitude: str = ""
    # Transient source text used to reconcile identities produced by older
    # normalizers. It is intentionally not part of the database schema.
    rawMissionType: str  = ""
    # Transient evidence from the mission report, stored only for a career with the
    # social RPG. ``None`` means that the report does not state the count in the
    # wording known so far.
    formationTookOff: int | None = None
    formationLanded: int | None = None
    # ``False`` only means that the report does not say so.
    formationShotDownEnemy: bool = False
    # Whether ``result`` comes from wording observed in a real report. An unknown
    # wording is also stored as Completed.
    resultStated: bool = False
    # ``None`` when the report does not say how the flight ended.
    landedHome: bool | None = None


@dataclass(frozen=True)
class MissionCompanion:
    """One other airman of the player's formation, as mission.log names him."""

    name: str
    aircraft: str


@dataclass(frozen=True)
class OtherAirman:
    """An airman of another flight of the player's squadron, on the same mission."""

    formation: str  # The squadron with the letter of the flight, such as `RFC-11-A`.
    name: str
    aircraft: str


@dataclass(frozen=True)
class RoutePoint:
    """One point of the route planned for the player's formation, in the simulator's own word."""

    kind: str
    altitude: int | None = None  # Metres.
    minutes: int | None = None  # How long to stay there.
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True)
class FlightPlan:
    """What the player was told before one flight, and the weather it had."""

    orders: str = ""
    weather: str = ""  # Empty when it could not be read for certain.
    route: tuple[RoutePoint, ...] = ()


@dataclass
class WoFFClaimConfirmation:
    """A claim that PilotLog reports as confirmed.

    The first four fields and ``account`` repeat the mission and the claimed aircraft as
    PilotLog and PilotClaims write them. ``date`` and ``time`` are those of the
    confirmation.
    """
    missionDate: str = ""
    missionTime: str = ""
    aircraft: str = ""
    enemyType: str = ""
    date: str = ""
    time: str = ""
    account: str = ""

@dataclass(frozen=True)
class WoFFServiceRecord:
    """One record of PilotSquads: where the pilot served, and what the game says happened."""

    date: str
    time: str
    region: str
    aerodrome: str
    squadron: str  # The game's own identifier, such as `RFC-11`.
    aircraft: str
    event: str  # The game's sentence.
    squadronName: str


@dataclass
class WoFFVictory:
    id:          str  = field(default_factory=_uid)
    pilotId:     str  = ""
    date:        str  = ""
    time:        str  = ""
    missionId:   str  = ""
    enemyType:   str  = ""
    victoryType: str  = ""
    location:    str  = ""
    # ``None`` means the source supplied no authoritative confirmation value.
    # Explicit negative evidence remains distinct as ``False``.
    confirmed:   bool | None = None
    witnesses:   str  = ""
    notes:       str  = ""
    sector:      str  = ""
    aircraft:    str  = ""
    source_file: str  = ""
    source_record_key: str = ""
    account:     str  = ""  # The player's own words.
    enemyUnit:   str  = ""
    enemyAirman: str  = ""
    formerWitnesses: str = ""  # What versions before schema 3.12 read as the witness; never stored.

@dataclass
class WoFFDecoration:
    id:          str = field(default_factory=_uid)
    pilotId:     str = ""
    name:        str = ""
    date:        str = ""
    citation:    str = ""
    source_file: str = ""

# The role of a member who flies in the second seat; a pilot has none.
OBSERVER = "observer"
# The simulator grants a leave only so many days after the enlistment or the last leave.
DAYS_BETWEEN_LEAVES = 15


@dataclass
class WoFFWingman:
    id:          str = field(default_factory=_uid)
    pilotId:     str = ""
    rank:        str = ""
    fName:       str = ""
    sName:       str = ""
    skill:       int = 0
    morale:      int = 0
    status:      str = "Active"
    missions:    int = 0
    flminutes:   int = 0
    bio:         str = ""
    # Stable personal evidence observed longitudinally in Dossier records. It
    # is not a native WoFF ID; persistence exists only to support conservative
    # reconciliation across generations.
    birthDate:   str = ""
    evidenceDate: str = ""
    evidenceLocation: str = ""
    # ``None`` keeps backwards-compatible programmatic objects authoritative.
    # Parsed Dossier records carry an explicit set so absent fields can preserve
    # richer stored values while explicit zero/empty values remain writable.
    role:        str = ""  # ``OBSERVER`` or empty.
    medals:      str = ""  # The game's names, one on each line; it states no dates.
    present_fields: frozenset[str] | None = None
