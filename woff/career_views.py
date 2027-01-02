"""Stored facts shown beside the closed ``ui_contracts`` screens, which have no field for them."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from .ace_medals import AceMedal
from .starting_items import StartingItems
from .ui_contracts import FieldValue, MissionId, PilotId

DEAD = frozenset({"Deceased", "Dead", "KIA"})  # The statuses of a pilot who died.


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
    member_id: str = ""  # The stable identity of a companion; two of them may share a name.
    observer: bool = False  # He flies in the second seat of the two-seaters.
    medals: tuple[str, ...] = ()  # Of a companion; the Dossier gives them no date.
    birth_place: str = ""
    papers: PilotPapers | None = None  # Of a companion who is a pilot: his badge and his paper.
    insignia: str = ""  # Of his rank: the name of its drawing, empty when there is none.

    @property
    def rank_and_role(self) -> str:
        if not self.observer:
            return self.rank
        return f"{self.rank}, observer" if self.rank else "Observer"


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
class PilotPapers:
    """When and where the pilot was born, the document that made him one, and what the player wrote.

    ``number`` and ``date`` are as the dossier shows them: the player's words, or else the suggestion.
    """

    born: FieldValue[datetime]
    birth_place: str
    age: int | None  # On the day of the career; None when it is not known or the pilot died.
    document: str
    word: str  # What stands for the number when there is none.
    number: str
    date: str
    suggested_number: str
    suggested_date: str
    biography: str
    holder: str = ""
    rank: str = ""  # With which he came; empty for a companion, whose rank of that day is not known.
    items: StartingItems = StartingItems()
    kingdom: str = ""  # Prussian or Bavarian, for a pilot of the German army.
    suggested_kingdom: str = ""
    rank_now: str = ""  # The one he holds; empty for a companion.
    insignia: str = ""  # Its drawing, if there is one.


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


class ServiceKind(Enum):
    """What one entry of the service record tells, in the word that the reader sees."""

    POSTING = "Posting"
    AIRCRAFT = "Aircraft"
    PROMOTION = "Promotion"
    DECORATION = "Decoration"
    NOTE = "Note"  # A sentence of the game that is not understood, in its own words.
    END = "End of service"


@dataclass(frozen=True)
class ServiceEntry:
    on: FieldValue[datetime]
    kind: ServiceKind
    title: str
    detail: str = ""


@dataclass(frozen=True)
class ServicePosting:
    """The time of the pilot in one squadron."""

    squadron: str
    base: FieldValue[str]  # The last one that the game stated there.
    since: FieldValue[datetime]
    until: FieldValue[datetime] | None  # None for the last posting, unless the day of the death is known.
    serving: bool
    missions: FieldValue[int]
    confirmed_victories: FieldValue[int]
    entries: tuple[ServiceEntry, ...]  # Oldest first.


@dataclass(frozen=True)
class ServiceRecord:
    since: FieldValue[datetime]
    rank: FieldValue[str]
    squadrons: int
    decorations: int
    postings: tuple[ServicePosting, ...]  # Newest first; empty until the game's file is read.
    undated_decorations: tuple[str, ...]


@dataclass(frozen=True)
class Companion:
    """Another airman of the pilot's formation on one flight."""

    name: FieldValue[str]
    aircraft: FieldValue[str]


@dataclass(frozen=True)
class OtherFlight:
    """Another flight of the pilot's squadron, on the same mission."""

    letter: str
    airmen: tuple[Companion, ...]


@dataclass(frozen=True)
class DaysWithoutFlying:
    """Days, both included, on which the pilot did not fly: the weather cancelled operations, or he was on leave."""

    first: date
    last: date
    weather: str = ""  # The simulator's own words; may be empty.
    on_leave: bool = False
    back: date | None = None  # The day he was back from the leave; without it, only its first day is known.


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
    flight: str = ""  # The letter of the pilot's own flight, when the game's file of that flight was read.
    other_flights: tuple[OtherFlight, ...] = ()


@dataclass(frozen=True)
class DossierPictures:
    """What the installed game shows for this pilot; anything without a certain match is left out."""

    photo: bytes | None
    medals: Mapping[str, bytes]  # By the name of the decoration.
    cards: frozenset[str] = frozenset()  # Names of the decorations that have an information card.


@dataclass(frozen=True)
class AcePilot:
    """What places the career's pilot among the aces."""

    name: str
    rank: str
    nation: str  # As stored.
    victories: int | None  # Confirmed ones, as the Dossier counts them.
    on: date
    fallen: bool = False  # The day is then the one of the last flight.


@dataclass(frozen=True)
class AceRow:
    """One airman in the order of confirmed victories."""

    place: int  # Equal scores share one.
    name: str
    rank: str
    nation: str
    victories: int
    died_on: date | None = None  # Only a death that the day of the list already knows.
    own: bool = False  # The pilot of the career.


@dataclass(frozen=True)
class AceStanding:
    """The career's pilot among the historical aces, as things stood on one day."""

    on: date
    nation: str  # "British"; empty when the nation of the career is not known.
    all_nations: bool
    victories: int | None  # Of the career's pilot; None when the record does not say.
    place: int | None  # None without a confirmed victory.
    listed: int  # Everyone with a victory by that day, the pilot included.
    ahead: AceRow | None  # The nearest airman with more victories.
    rows: tuple[AceRow | int, ...]  # The first places and those around the pilot; a number counts who is left out.
    fallen: bool = False


@dataclass(frozen=True)
class NewsStory:
    """One story of the game's newspaper, in its own words."""

    day: date
    headline: str
    text: str
    picture: bytes | None


@dataclass(frozen=True)
class Masthead:
    """The page of a newspaper of the game, and where its name is on it."""

    page: bytes
    edges: tuple[float, float, float, float]  # Left, top, right and bottom, as shares of the page.


@dataclass(frozen=True)
class FallenAirman:
    """An airman of the pilot's side who died in the week, whatever the cause: the game records none."""

    name: str
    rank: str
    nation: str  # "British"; empty for a companion of the career.
    victories: int | None  # None when the game does not say, or for a companion.
    died_on: date


@dataclass(frozen=True)
class WarWeek:
    """What the player may know of one week of the war, from its Monday on."""

    starts_on: date
    known_until: date  # The Sunday, or the day of the career when that comes first.
    side: str  # "Allied" or "German"; empty when the nation of the career is not known.
    masthead: Masthead | None
    stories: tuple[NewsStory, ...] | None  # Oldest first; None when they cannot be read.
    fallen: tuple[FallenAirman, ...] | None  # In the same way.
    companions: tuple[FallenAirman, ...]
    has_earlier: bool
    has_later: bool
    over: bool = False  # The pilot died, so the last day is the one of the last flight.


@dataclass(frozen=True)
class MapPlace:
    """Decimal degrees, north and east positive."""

    latitude: float
    longitude: float


@dataclass(frozen=True)
class FrontLine:
    """The front as the simulator draws it from one day on."""

    since: date
    points: tuple[MapPlace, ...]


@dataclass(frozen=True)
class MapFlight:
    """One flight whose target has a recorded place."""

    mission_id: MissionId
    on: date
    target: FieldValue[str]
    place: MapPlace
    minutes: FieldValue[int]
    aerodrome: str  # Empty when the record does not say.
    sector: str
    route: tuple[MapPlace, ...]  # As planned; empty without a stored one.
    airfield: MapPlace | None = None  # From the installed game, as the front.
    front: FrontLine | None = None


@dataclass(frozen=True)
class CampaignMap:
    """The flights of a career that have a place, oldest first."""

    flights: tuple[MapFlight, ...]
    missions: int  # Every recorded one with a date.


@dataclass(frozen=True)
class CampaignPlace:
    """Where and when the career stands."""

    base: str  # Empty when the game did not state it.
    on: date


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
    medals: tuple[AceMedal, ...] = ()  # Received by that day; the game has none, so they are the project's.
    insignia: str = ""  # Of that rank, as for a CareerMember.


def squadron_unit(name: str) -> str:
    """One spelling: the Dossier writes `Escadrille N 112` where the squadron file has `Esc N 112`, or the reverse."""
    return " ".join("esc" if word == "escadrille" else word for word in name.casefold().split())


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
    other_names: tuple[str, ...]  # Of the game's file, and in every period of it.

    def title(self, stated: str) -> str:
        """The name that the career states, unless it is the one of another squadron."""
        known = {squadron_unit(name) for name in (self.name, *self.other_names)}
        return stated if squadron_unit(stated) in known else self.name or stated


class StoryState(Enum):
    """What the social RPG of one career allows now."""

    ENDED_BEFORE = "ended-before"  # The career ended without a story.
    NO_DATE = "no-date"
    CAN_BEGIN = "can-begin"
    ACTIVE = "active"
    NEWER_RULES = "newer-rules"  # Active, with the rules of an earlier version.
    ENDED = "ended"  # The career ended after the story began.
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class StoryOwner:
    """The career and the Campaign World that a part of a story belongs to."""

    career: PilotId
    world: str


@dataclass(frozen=True)
class StoryCause:
    """What moved a state. The window chooses the sentence for the kind."""

    kind: str
    raised: bool
    on: date | None = None
    person: str = ""
    trait: str = ""
    held: bool = False
    role: str = ""  # Of the person, when WoFF Mate created him: as in ``CompanionStory``.
    count: int = 1  # How many flights, the first one on that date.


@dataclass(frozen=True)
class StoryBand:
    band: str
    causes: tuple[StoryCause, ...] = ()


@dataclass(frozen=True)
class PilotCondition:
    owner: StoryOwner
    fatigue: StoryBand
    morale: StoryBand
    stress: StoryBand
    mourning: str = ""  # The man whose loss weighs most on the pilot today.
    squadron: str = ""  # Whether the squadron "weighs" on him or "lifts" him, when he would notice.


@dataclass(frozen=True)
class SquadronSpirits:
    """How the squadron is as a whole."""

    owner: StoryOwner
    spirits: StoryBand


class StorySubject(Enum):
    TRAIT = "trait"
    STRESS = "stress"
    MORALE = "morale"
    FATIGUE = "fatigue"
    REGARD = "regard"
    SQUADRON = "squadron"
    GOAL = "goal"


@dataclass(frozen=True)
class StoryChange:
    """A change of band, or of a Trait, or the end of a goal, since the last day with a flight."""

    owner: StoryOwner
    subject: StorySubject
    before: str  # Empty for a Trait gained. For a goal, which one it was.
    now: str  # Empty for a Trait lost. For a goal, ``met`` or ``missed``.
    cause: StoryCause | None = None
    person: str = ""  # The identity of the companion of a regard.


@dataclass(frozen=True)
class HeldTrait:
    owner: StoryOwner
    trait: str
    gained_on: date


@dataclass(frozen=True)
class StoryMemory:
    kind: str
    person: str
    on: date
    band: str


@dataclass(frozen=True)
class CompanionStory:
    """One companion in service with the pilot, one of the ground crew, or a man of his flights."""

    owner: StoryOwner
    person: str
    name: str
    role: str = ""  # ``mechanic`` or ``adjutant``, only for the ground crew.
    descriptors: tuple[str, ...] = ()
    regard: StoryBand | None = None  # None when he was already dead when first known.
    familiarity: str = ""
    memories: tuple[StoryMemory, ...] = ()
    dead: bool = False
    frozen_on: date | None = None  # When his relationship with the pilot stopped changing.
    from_flights: bool = False  # Known only by name, from the formations of mission.log.
    absent: bool = False  # He has not flown with the pilot lately.
    mourning: str = ""  # The man whom he mourns today.

    @property
    def fictional(self) -> bool:
        return bool(self.role)


@dataclass(frozen=True)
class StoryEncounter:
    """A companion who waits for an answer, or who had one. The window chooses his lines."""

    owner: StoryOwner
    key: str
    person: str
    name: str
    role: str  # As in ``CompanionStory``, or ``observer``.
    encounter: int
    opening: int  # 2 when he had already asked once.
    about: str = ""  # The man whom the opening names.
    closed: tuple[str, str, str] = ("", "", "")  # The mark that closes each answer now.
    answer: int = 0
    own_way: bool = False  # Whether the answer met his character.


@dataclass(frozen=True)
class StoryGoal:
    """A goal of the pilot, set or possible. The window has the words for its name."""

    name: str
    last_day: date
    men: tuple[str, ...] = ()  # The companions who count for it.


@dataclass(frozen=True)
class OpenGoal:
    """The goal that the pilot has set himself, and how far he is."""

    goal: StoryGoal
    key: str
    kind: str  # What counts for it: ``victories``, ``companions``, ``own machine``...
    count: int = 0  # The victories confirmed, or the flying days in a row.
    waiting: int = 0  # The claims without a decision.
    overdue: bool = False  # Its last day has passed, and a record is still missing.
    free: bool = False  # He chose it on this same date, so he may still choose again.


@dataclass(frozen=True)
class PilotGoals:
    """What the pilot has set himself, or what he can set now."""

    owner: StoryOwner
    current: OpenGoal | None = None
    possible: tuple[StoryGoal, ...] = ()
    closed: str = ""  # The name of his last goal, when it was closed and counts for nothing.


@dataclass(frozen=True)
class CareerStory:
    """The social RPG of one career, in words. It holds no simulated number."""

    career: PilotId
    state: StoryState
    begins_after: date | None = None  # The activation date, or the one that would be used.
    owner: StoryOwner | None = None
    condition: PilotCondition | None = None
    changes: tuple[StoryChange, ...] = ()
    traits: tuple[HeldTrait, ...] = ()
    companions: tuple[CompanionStory, ...] = ()
    encounters: tuple[StoryEncounter, ...] = ()  # Those open to an answer and those answered.
    squadron: SquadronSpirits | None = None
    gains: tuple[str, ...] = ()  # What the newer rules would bring to this story.
    goals: PilotGoals | None = None

    def __post_init__(self) -> None:
        parts = [*self.changes, *self.traits, *self.companions, *self.encounters]
        if self.condition is not None:
            parts.append(self.condition)
        if self.squadron is not None:
            parts.append(self.squadron)
        if self.goals is not None:
            parts.append(self.goals)
        if any(part.owner != self.owner for part in parts):
            raise ValueError("a part of the story belongs to another career or world")
        if self.owner is not None and self.owner.career != self.career:
            raise ValueError("the story belongs to another career")

    @property
    def is_told(self) -> bool:
        """Whether the story began, and could be read."""
        return self.owner is not None
