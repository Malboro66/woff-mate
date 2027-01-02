"""Experimental Qt Widgets shell; no production service or mutable model imports."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import date
from functools import partial
from typing import NamedTuple, Protocol

from PySide6.QtCore import (
    QCoreApplication,
    QDir,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QColor,
    QFontMetrics,
    QIcon,
    QPainter,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStyle,
    QStyleOptionComboBox,
    QStylePainter,
    QVBoxLayout,
    QWidget,
)

from ..career_views import (
    DEAD,
    AceStanding,
    CampaignFeed,
    CampaignMap,
    CampaignPlace,
    CareerFigures,
    CareerMember,
    CareerNotes,
    CareerStory,
    ClaimsBook,
    DaysWithoutFlying,
    Decoration,
    DossierPictures,
    HistoricalPilot,
    Memorial,
    MissionReport,
    PilotPapers,
    ServiceRecord,
    SquadronGap,
    SquadronPeriod,
    StoryEncounter,
    StoryState,
    WarWeek,
)
from ..ui_contracts import (
    DiaryEntryId,
    DiaryEntryView,
    FieldValue,
    MissionId,
    MissionsSnapshot,
    MissionSummary,
    OperationsSnapshot,
    PilotDossierSnapshot,
    PilotId,
    ScreenState,
    SnapshotEnvelope,
    SnapshotReason,
    SquadronSnapshot,
    SystemStatusSnapshot,
    WarDiarySnapshot,
    WarningCode,
)
from ..ui_theme import COLORS, SIZES, stylesheet
from .aces import AcesPage
from .book_pdf import BookError, write_book
from .campaign_map import CampaignMapPage, FlightMap, MapPicture, MapPlaceShown
from .career_book import BookPlace, CareerBookPage, file_name, read_career
from .claims import ClaimsBookPage, stamps_of
from .diary import DIARY_PAGE, DiaryPage
from .fixtures import SCREENS, CareerOption, FixturePresentation, ReportsView, Snapshot
from .formatting import (
    coverage_text,
    date_text,
    day_text,
    long_day_text,
    month_name,
    observed_text,
    slot_text,
    squadron_roster,
)
from .formatting import field_text as _field_text
from .items import PaperSheet, items_card, paper_link, rank_card
from .mission_report import MissionReportPage
from .missions import (
    OPEN_MAP,
    Diary,
    MissionLog,
    MissionPanel,
    MissionTable,
    index_diary,
)
from .notices import Action, mission_not_found, notice_for
from .operations import (
    Flights,
    LastFlights,
    LatestFlight,
    NoFlight,
    OperationsPage,
    PilotCard,
)
from .overview import (
    IdentityCard,
    MedalCard,
    OperationsCard,
    card_name,
    decoration,
    dossier_footer,
    dossier_statistics,
    operations_statistics,
)
from .painting import ASSETS, heading_families, svg_pixmap
from .papers import CHANGE, WRITE, BiographyCard, Draft, PapersPage, papers_fields
from .reports import MemorialCard, UnreadMemorialCard, statistics_report
from .service_record import ServiceRecordPage
from .squadron import PilotProfile, SquadronHistory, SquadronRoster
from .story import (
    BearingCard,
    ChoiceCard,
    CompanionPage,
    DossierStoryCard,
    EncounterPage,
    FlightCard,
    GoalCard,
    GroundCrewCard,
    OutcomeCard,
    PeopleCard,
    SinceCard,
    SquadronCard,
    WaitingCard,
    begin_card,
    link_card,
    no_date_card,
    rules_card,
    unreadable_card,
)
from .story_text import TOWARD_NOTE
from .war_week import WarWeekPage, WeekPlace
from .widgets import (
    Adaptive,
    BrassPlate,
    Columns,
    FocusReveal,
    HeadingPurpose,
    NameButton,
    NoticeFrame,
    Page,
    action_row,
    card,
    link,
    restyle,
    text,
)

_Record = MissionId | DiaryEntryId


class _ClaimsPlace(NamedTuple):
    claim: str | None = None
    mission: MissionId | None = None


_NOT_KEPT = "Your words were not kept. Nothing was changed. Try to save again."
_OPEN_CLAIMS = "Open the claims book"
_OPEN_SERVICE = "Open the service record"
_OPEN_ACES = "See your place among the aces"
_OPEN_BOOK = "Make the career book"
_OPEN_WEEK = "Read the news of the week"
# Pages with their own heading.
_BOOKS = (ClaimsBookPage, ServiceRecordPage, AcesPage, CareerBookPage, CampaignMapPage, WarWeekPage, PapersPage)
COMPACT = 1000  # Window width, in logical pixels, below which the shell compacts.
_PURPOSES = {
    "OPR-01": "Where this career stands.",
    "DOS-01": "Who this pilot is and what the record confirms.",
    "MIS-01": "Recorded flights, newest first.",
    "JRN-01": "Your days, newest first.",
}
_ON_DARK, _BRASS = COLORS["color.text.on-dark"], COLORS["color.accent.brass"]
_CAREER_PARTS = Qt.ItemDataRole.UserRole + 1
_NOT_READING = {
    CampaignFeed.RETRYING: "New flights cannot be read right now. WoFF Mate tries again by itself.",
    CampaignFeed.FAILED: "New flights are not being read. Close WoFF Mate and open it again.",
}
_FEED_STATUS = {
    CampaignFeed.CLOSED: "This window only reads the local database. The watchdog imports new flights; "
                         "open a view again to see them.",
    CampaignFeed.READING: "WoFF Mate is reading your campaign files. It never changes them.",
    CampaignFeed.WATCHING: "New flights appear here by themselves. WoFF Mate only reads your campaign "
                           "files and never changes them.",
    **_NOT_READING,
}
# The database gave no answer now; any other reason is an answer, which a new reading would repeat.
_NO_ANSWER = (SnapshotReason.QUERY_FAILED, SnapshotReason.SOURCE_UNAVAILABLE)
_SHORT_NAME = 12  # Approximate characters of a name kept before the details shorten.


class Presentation(Protocol):
    """What the window reads: careers and closed snapshots, never a source."""

    @property
    def careers(self) -> tuple[CareerOption, ...]: ...

    def snapshot(self, screen: str, career_id: PilotId | None,
                 state: str = "ready") -> tuple[str, Snapshot]: ...


class LivePresentation(Presentation, Protocol):
    """Stored careers instead of the synthetic catalog; still closed values only."""

    def notes(self, career_id: PilotId) -> CareerNotes: ...

    def figures(self, career_id: PilotId) -> CareerFigures | None: ...

    def memorial(self, career_id: PilotId) -> Memorial | None: ...

    def mission_records(self, career_id: PilotId) -> object: ...

    def mission_report(self, career_id: PilotId, mission_id: MissionId) -> MissionReport | None: ...

    def claims_book(self, career_id: PilotId) -> ClaimsBook | None: ...

    def service_record(self, career_id: PilotId) -> ServiceRecord | None: ...

    def papers(self, career_id: PilotId) -> PilotPapers | None: ...

    def ace_standing(self, career_id: PilotId, all_nations: bool) -> AceStanding | SquadronGap: ...

    def war_week(self, career_id: PilotId, starts_on: date | None) -> WarWeek | SquadronGap: ...

    def campaign_map(self, career_id: PilotId) -> CampaignMap | None: ...

    def map_picture(self) -> bytes | None: ...

    def campaign_place(self, career_id: PilotId) -> CampaignPlace | None: ...

    def flight_minutes(self, career_id: PilotId) -> Mapping[MissionId, FieldValue[int]]: ...

    def days_without_flying(self, career_id: PilotId) -> tuple[DaysWithoutFlying, ...]: ...

    def facts(self, career_id: PilotId) -> object: ...

    def flights(self) -> Mapping[MissionId, PilotId] | None: ...

    def squadron_period(self, career_id: PilotId) -> SquadronPeriod | SquadronGap: ...

    def pictures(self, career_id: PilotId) -> DossierPictures: ...

    def medal_pictures(self, career_id: PilotId, names: Sequence[str]) -> Mapping[str, bytes]: ...

    def medal_card(self, career_id: PilotId, medal: str) -> bytes | None: ...

    def story(self, career_id: PilotId) -> CareerStory | None: ...

    def squadron_names(self, career_id: PilotId) -> tuple[str, ...]: ...


class StoryActions(Protocol):
    """The only actions that write, and the choices that the window remembers."""

    def begin(self, career: str, squadron_names: tuple[str, ...]) -> Future[bool]: ...

    def use_new_rules(self, career: str, squadron_names: tuple[str, ...]) -> Future[bool]: ...

    def answer(self, career: str, encounter: str, number: int) -> Future[bool]: ...

    def set_goal(self, career: str, name: str) -> Future[bool]: ...

    def give_up_goal(self, career: str, key: str) -> Future[bool]: ...

    def keep_papers(self, career: str, number: str | None, day: str | None,
                    biography: str, kingdom: str | None = None) -> Future[bool]: ...

    def postponed(self, career: str) -> bool: ...

    def postpone(self, career: str) -> None: ...

    def keeps_rules(self, career: str) -> bool: ...

    def keep_rules(self, career: str) -> None: ...


@dataclass
class _StoryWork:
    """One press of a story button: in progress while the result has no answer."""

    begins: bool  # Otherwise it moves the story to newer rules.
    result: Future[bool]
    worked: bool | None = None
    told: bool = False  # Whether a page already showed what came of it.


@dataclass
class _Talk:
    """An answer to one encounter: in progress while the result has no answer."""

    career: PilotId
    key: str
    result: Future[bool]
    worked: bool | None = None
    told: bool = False  # Whether his page already showed what came of it.


@dataclass
class _GoalDesk:
    """The card of the goal of one career: what is marked in it, and a press on its way to the database."""

    career: PilotId
    draw: Callable[[], None]
    start: Callable[[_GoalDesk, Callable[[StoryActions], Future[bool]]], None]
    chosen: str = ""
    leaving: bool = False
    pressed: str = ""
    """What the card says if the last press fails."""
    failure: str = ""
    told: bool = False  # Whether the card already showed the failure.
    result: Future[bool] | None = None

    @property
    def working(self) -> bool:
        return self.result is not None

    def choose(self, name: str) -> None:
        self.chosen = name

    def ask(self) -> None:
        self.leaving, self.failure = True, ""
        self.draw()

    def keep(self) -> None:
        self.leaving = False
        self.draw()

    def set_goal(self, name: str) -> None:
        self.pressed = "Your goal was not set. Your records were not changed."
        self.start(self, lambda actions: actions.set_goal(self.career.value, name))

    def give_up(self, key: str) -> None:
        self.pressed = "Your goal was not given up. Your records were not changed."
        self.start(self, lambda actions: actions.give_up_goal(self.career.value, key))


@dataclass
class _Keeping:
    """The papers of one career on their way to the database: in progress while there is no answer."""

    career: PilotId
    result: Future[bool]


def _career_parts(option: CareerOption, namesake: bool) -> list[str]:
    """Name, details and, only when another career has the same name, what tells them apart."""
    details = "".join(f", {field.value}" for field in (option.service, option.squadron)
                      if field.value is not None)
    slot = ("" if not namesake
            else f" ({slot_text(option.source_slot)})" if option.source_slot.value is not None
            else f" (career {option.pilot_id.value})")
    return [_field_text(option.display_name), details, slot]


def _fit_career(parts: list[str], metrics: QFontMetrics, room: int) -> str:
    """Shorten until it fits. What tells careers apart stays whole: the slot, or else the name."""
    name, details, slot = parts
    width = metrics.horizontalAdvance
    if width(name + details + slot) <= room:
        return name + details + slot
    # Beside a slot, details give way only once the name is down to a recognizable start.
    short = name if not slot or len(name) <= _SHORT_NAME else f"{name[:_SHORT_NAME]}…"
    free = room - width(slot)
    allowed = max(0, min(free, max(free - width(details), width(short))))
    if allowed < width(name):  # Qt can elide even at the exact width, because it rounds.
        name = metrics.elidedText(name, Qt.TextElideMode.ElideRight, allowed)
    details = metrics.elidedText(details, Qt.TextElideMode.ElideRight, max(0, free - width(name)))
    return name + details + slot


def _award_caption(award: Decoration) -> str:
    return f"{award.name}, {date_text(award.awarded_on)}" if award.awarded_on.value is not None else award.name


def _has_payload(snapshot: Snapshot) -> bool:
    names = ("pilot", "statistics", "recent_missions", "missions", "squadron", "members",
             "entries", "reports", "profile", "diagnostics")
    return any(getattr(snapshot, name, None) for name in names)


class _SelectorPainter(QObject):
    """Fit the closed selector without hiding which homonym is selected, and draw its arrow."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Paint or not isinstance(obj, QComboBox):
            return False
        option = QStyleOptionComboBox()
        obj.initStyleOption(option)
        painter = QStylePainter(obj)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        room = obj.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option,
            QStyle.SubControl.SC_ComboBoxEditField, obj).width()
        parts = obj.currentData(_CAREER_PARTS)
        if parts:
            name, details, slot = parts
            if obj.window().width() < COMPACT:
                details = ""  # The open list and the tooltip still show everything.
            option.currentText = _fit_career([name, details, slot], option.fontMetrics,
                                             room - SIZES["space.1"])
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)
        half = SIZES["space.1"]
        center = QPointF(obj.width() - SIZES["space.4"], obj.height() / 2)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(_ON_DARK), 1.5))
        painter.drawPolyline([center + QPointF(-half, -half / 2), center + QPointF(0, half / 2),
                              center + QPointF(half, -half / 2)])
        painter.end()
        return True


class _ResizeWatch(QObject):
    """Start a timer, which owns this filter, whenever the watched widget changes size."""

    def __init__(self, timer: QTimer) -> None:
        super().__init__(timer)
        self._timer = timer

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self._timer.start()
        return False


class P0Window(QMainWindow):
    def __init__(self, fixtures: Presentation | None = None,
                 live: LivePresentation | None = None, story_actions: StoryActions | None = None) -> None:
        super().__init__()
        self._live = live
        self._actions = story_actions
        self._work: dict[PilotId, _StoryWork] = {}
        self._story_choice = False  # Whether the dossier shows the card that its link opens.
        # The next page shows this companion of the squadron story; every later one, the list.
        self._companion_id: str | None = None
        # The next page of this destination is this encounter; every later one, the page below.
        self._encounter: tuple[str, str] | None = None
        self._talk: _Talk | None = None
        # The next page of the dossier is the one where the player writes; every later one, the dossier.
        self._writing = False
        self._paper_open = False
        self._companion_paper: str | None = None
        self._drafts: dict[PilotId, Draft] = {}  # What he wrote and did not save, until the window closes.
        self._keeping: _Keeping | None = None
        self._desks: dict[PilotId, _GoalDesk] = {}
        self._not_kept: set[PilotId] = set()  # Whose draft could not be saved, until it is or he gives up.
        self._answered = QTimer(self, interval=100)
        self._answered.timeout.connect(self._read_answers)
        self.fixtures: Presentation = live or fixtures or FixturePresentation()
        self.active_career_id: PilotId | None = self.fixtures.careers[0].pilot_id
        self._feed = CampaignFeed.CLOSED
        # The missions stored when the first reading ended; a later one was flown with this window open.
        self._flights: Mapping[MissionId, PilotId] | None = None
        self._facts: object = None  # What the last refresh found, whatever career it was.
        self.destination = "OPR-01"
        self.fixture_state = "ready"
        self.current_snapshot: Snapshot | None = None
        self.current_case_id = ""
        # Scroll offsets of the active career only, by destination and state.
        self._scroll_offsets: dict[tuple[str, ScreenState], int] = {}
        self._rendered: tuple[str, ScreenState] | None = None
        # Page images redrawn in place when the device pixel ratio changes.
        self._page_images: list[Callable[[float], None]] = []
        self._image_ratio = 0.0
        # Page parts that change their layout with the content width.
        self._page_parts: list[Adaptive] = []
        self._known_waiting: dict[PilotId, set[str]] = {}  # Who waited in each career when last drawn.
        self._story_place: object = None  # The page and career of the open card or answer.
        self._told = False  # Whether Operations shows a card of the squadron story.
        # The selected mission belongs to the active career, not to one page.
        self._mission_id: MissionId | None = None
        self._diary_page = 0
        # The next page shows the profile of this historical pilot; every later one, the list.
        self._profile_id: str | None = None
        # In the same way, the information card of this award of the dossier.
        self._award: Decoration | None = None
        # And the full report of this mission of the log.
        self._report_id: MissionId | None = None
        # Or the claims book, open on this claim or on the first claim of this mission.
        self._claims: _ClaimsPlace | None = None
        # Or the service record.
        self._service = False
        # Or, over the reports, the aces: of the pilot's nation, or of all when it is True.
        self._aces: bool | None = None
        # Or the choices of the career book.
        self._book: BookPlace | None = None
        # Or a week of the war.
        self._week: WeekPlace | None = None
        # Or, over the mission log, the map.
        self._map: MapPlaceShown | None = None
        # The map of the game, read once and only when a page shows a flight on it.
        self._picture: MapPicture | None = None
        self._history_read: PilotId | None = None  # The career whose squadron history is open.
        self._picture_due = QTimer(self, singleShot=True, interval=0)
        self._picture_due.timeout.connect(self._read_map_picture)
        self._asking = False  # While the system asks where to save the book.
        self._period: SquadronPeriod | SquadronGap = SquadronGap.NO_GAME_FOLDER
        # A link asks for one record; the next page takes the request and the focus.
        self._requested: _Record | None = None
        self._arrival: QWidget | None = None
        # Whether the selected mission is on screen, noted at the last settled window size.
        self._row_shown = False
        self._settled_size = QSize()
        # The strip may wrap only after the window resize, which shortens the page once more.
        self._resized = QTimer(self, singleShot=True, interval=0)
        self._resized.timeout.connect(self._keep_row_on_screen)
        self.setWindowTitle("WoFF Mate — Synthetic P0" if live is None else
                            "WoFF Mate — Experimental, read-only" if story_actions is None else
                            "WoFF Mate — Experimental")
        self.setWindowIcon(QIcon(str(ASSETS / "branding/woff_mate_app.ico")))
        self.resize(1440, 900)
        self.setMinimumSize(680, 520)
        self.setStyleSheet(stylesheet(heading_families()))
        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        outer = QHBoxLayout()
        shell_layout.addLayout(outer, 1)
        rail = QWidget()
        rail.setObjectName("rail")
        self.rail = rail
        rail.setFixedWidth(256)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(0, SIZES["space.4"], 0, SIZES["space.4"])
        rail_layout.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(SIZES["space.4"], 0, SIZES["space.4"], 0)
        brand_row.setSpacing(SIZES["space.2"])
        self.brand_symbol = QLabel()
        brand_row.addWidget(self.brand_symbol)
        self.brand_name = QLabel("WoFF Mate")
        self.brand_name.setObjectName("brand")
        brand_row.addWidget(self.brand_name)
        brand_row.addStretch()
        rail_layout.addLayout(brand_row)
        self.skip = QPushButton("Skip to content")
        self.skip.setObjectName("skip")
        self.skip.clicked.connect(lambda: self.heading.setFocus())
        rail_layout.addWidget(self.skip)
        self._lift_skip(rail_layout)
        rail_layout.addSpacing(SIZES["space.6"])
        self.nav_buttons: dict[str, QPushButton] = {}
        for screen, title, icon in SCREENS[:6]:
            button = self._nav_button(screen, title, icon)
            rail_layout.addWidget(button)
        rail_layout.addStretch()
        screen, title, icon = SCREENS[6]
        rail_layout.addWidget(self._nav_button(screen, title, icon))
        outer.addWidget(rail)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        outer.addWidget(right, 1)
        context = QWidget()
        context.setObjectName("context")
        self._context_layout = QHBoxLayout(context)
        self._context_layout.setSpacing(SIZES["space.4"])
        selector = self._selector = QWidget()
        selector.setMaximumWidth(720)
        career_row = QHBoxLayout(selector)
        career_row.setContentsMargins(0, 0, 0, 0)
        career_row.setSpacing(SIZES["space.4"])
        selector_label = QLabel("Career")
        selector_label.setObjectName("muted")
        career_row.addWidget(selector_label)
        self.career = QComboBox()
        self.career.setAccessibleName("Select synthetic career")
        self.career.setMinimumWidth(220)
        for option in self.fixtures.careers:
            self.career.addItem(f"{_field_text(option.display_name)} · WoFF Pilot {_field_text(option.source_slot)}", option.pilot_id.value)
        self.career.currentIndexChanged.connect(self._career_changed)
        career_row.addWidget(self.career, 1)
        self._describe_careers()
        self._context_layout.addWidget(selector, 1)
        self._context_layout.addStretch()
        self._data_class = text("Synthetic data, read-only" if live is None else "")
        self._data_class.setWordWrap(False)
        self._context_layout.addWidget(self._data_class)
        self.plate = BrassPlate()
        self._placed = False  # Whether the career on screen has a day to engrave.
        self._context_layout.addWidget(self.plate)
        self.plate.hide()
        right_layout.addWidget(context)
        scroll = QScrollArea()
        self.scroll_area = scroll
        scroll.verticalScrollBar().valueChanged.connect(self._note_row)
        scroll.verticalScrollBar().valueChanged.connect(self._follow_diary)
        scroll.viewport().installEventFilter(_ResizeWatch(self._resized))
        self._return_to_top_on_skip()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.page = Page()
        self.page_layout = QVBoxLayout(self.page)
        self.page_layout.setSpacing(0)
        scroll.setWidget(self.page)
        right_layout.addWidget(scroll, 1)
        strip = self._demonstration_strip()
        shell_layout.addWidget(strip)
        if live is not None:
            strip.hide()  # Scenarios exist only in the synthetic catalog.
            self._name_live_controls()
        self._render(focus=False)
        # Structural tab order: skip, selector, navigation, status, page controls.
        QWidget.setTabOrder(self.skip, self.career)
        previous: QWidget = self.career
        for screen, _, _ in SCREENS:
            QWidget.setTabOrder(previous, self.nav_buttons[screen])
            previous = self.nav_buttons[screen]
        QWidget.setTabOrder(previous, self.state_picker)

    def _name_live_controls(self) -> None:
        self.career.setAccessibleName("Select career")

    def _lift_skip(self, rail_layout: QVBoxLayout) -> None:
        """Keep the skip control first in the Tab order, over the brand and out of the layout."""
        rail_layout.removeWidget(self.skip)
        self.skip.raise_()
        self.skip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.skip.installEventFilter(FocusReveal(self.skip))

    def _demonstration_strip(self) -> QWidget:
        """The scenario on screen and its selector, visible in every state."""
        strip = QWidget()
        strip.setObjectName("strip")
        self._strip_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, strip)
        margin, edge = SIZES["space.4"], SIZES["space.2"]
        self._strip_layout.setContentsMargins(margin, edge, margin, edge)
        self._strip_layout.setSpacing(edge)
        self.scenario = text("")
        self._strip_layout.addWidget(self.scenario, 1)
        state_row = QHBoxLayout()
        state_row.setSpacing(SIZES["space.3"])
        self.state_picker = QComboBox()
        self.state_picker.setAccessibleName("P0 fixture state")
        for state in ("ready", "loading", "empty", "missing", "stale/unavailable", "error"):
            self.state_picker.addItem(state)
        self.state_picker.currentTextChanged.connect(self.set_fixture_state)
        self.state_picker.installEventFilter(_SelectorPainter(self.state_picker))
        caption = QLabel("P0 FIXTURE STATE")
        caption.setObjectName("muted")
        state_row.addWidget(caption)
        state_row.addWidget(self.state_picker)
        state_row.addStretch()
        self._strip_layout.addLayout(state_row)
        return strip

    def fit_to_screen(self) -> None:
        """Open no larger than the free screen area, window frame included."""
        frame = self.style().pixelMetric(QStyle.PixelMetric.PM_TitleBarHeight, None, self)
        free = self.screen().availableGeometry().size() - QSize(0, frame)
        self.resize(self.size().boundedTo(free).expandedTo(self.minimumSize()))

    def resizeEvent(self, event: QResizeEvent) -> None:
        compact = self.width() < COMPACT
        restyle(self.brand_name, "compact", "true" if compact else "false")
        self.nav_buttons["SYS-01"].setText("Data && System\nStatus" if compact else "Data && System Status")
        size = self._brand_size()
        # Native font metrics vary by platform. Reserve the brand's actual
        # width plus symbol, layout spacing and rail margins before shrinking.
        self.brand_name.ensurePolished()
        brand_width = self.brand_name.fontMetrics().horizontalAdvance(self.brand_name.text())
        for button in self.nav_buttons.values():
            button.ensurePolished()
        # The style's 40 px floor lets a short window squeeze the two-line label.
        status = self.nav_buttons["SYS-01"]
        status.setMinimumHeight(status.minimumSizeHint().height())
        button_width = max(button.sizeHint().width() for button in self.nav_buttons.values())
        spacing = SIZES["space.2"] + 2 * SIZES["space.4"] + SIZES["border.focus"]
        self.skip.ensurePolished()
        skip_width = self.skip.sizeHint().width() + 2 * SIZES["space.2"]
        self.rail.setFixedWidth(max(184 if compact else 256, brand_width + size + spacing,
                                    button_width, skip_width))
        self.skip.setGeometry(QRect(SIZES["space.2"], SIZES["space.3"],
                                    self.rail.width() - 2 * SIZES["space.2"], SIZES["size.control"]))
        side, edge = SIZES["space.6" if compact else "space.8"], SIZES["space.3"]
        self._context_layout.setContentsMargins(side, edge, side, edge)
        # The strip names the data class too; a compact bar keeps the room for the career.
        self._show_context()
        self._strip_layout.setDirection(QBoxLayout.Direction.TopToBottom if compact
                                        else QBoxLayout.Direction.LeftToRight)
        self._draw_brand(self.devicePixelRatioF())
        self._adapt_page()
        super().resizeEvent(event)
        self._keep_row_on_screen()

    def _show_context(self) -> None:
        wide = self.width() >= COMPACT
        if not wide or not self._placed:
            self._data_class.setVisible(wide and bool(self._data_class.text()))
            self.plate.hide()
            return
        margins, gap = self._context_layout.contentsMargins(), self._context_layout.spacing()
        room = (self.width() - self.rail.width() - margins.left() - margins.right()
                - self._selector.minimumSizeHint().width() - 2 * gap)
        self.plate.fit(room)
        # The note is gone in a moment, so it gives way to the plate.
        note = self._data_class.sizeHint().width() + gap if self._data_class.text() else 0
        self._data_class.setVisible(0 < note <= room - self.plate.sizeHint().width())
        self.plate.show()

    def _engrave_plate(self) -> None:
        """The base and the day of the career on screen."""
        place = (self._live.campaign_place(self.active_career_id)
                 if self._live is not None and self.active_career_id is not None else None)
        self._placed = place is not None
        if place is not None:
            self.plate.show_place(place.base, long_day_text(place.on))
        self._show_context()

    def _mission_table(self) -> MissionTable | None:
        return self.page.findChild(MissionTable)

    def _note_row(self) -> None:
        """Remember whether the reader sees the selected mission; a resize in progress is no answer."""
        if self.size() != self._settled_size:
            return
        table = self._mission_table()
        self._row_shown = False
        if table is not None and table.selected_row() is not None:
            view = self.scroll_area.viewport()
            row = table.selected_rect()
            self._row_shown = view.rect().intersects(row.translated(table.mapTo(view, QPoint(0, 0))))

    def _keep_row_on_screen(self) -> None:
        """A new layout must not move the selected mission out of the page the reader sees."""
        table = self._mission_table()
        if table is not None and self._row_shown:
            self._settle_layout()
            self._reveal_row(table)
        self._settled_size = self.size()
        self._note_row()

    def _brand_size(self) -> int:
        return SIZES["space.6" if self.width() < COMPACT else "space.8"]

    def _adapt_page(self) -> None:
        """Choose the layout from the logical content width: window minus rail and margins."""
        side = SIZES["space.6" if self.width() < COMPACT else "space.8"]
        self.page_layout.setContentsMargins(side, SIZES["space.6"], side, side)
        content = self.width() - self.rail.width() - 2 * side
        for part in self._page_parts:
            part.adapt(content)

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        if event.type() in (QEvent.Type.Show, QEvent.Type.ScreenChangeInternal,
                            QEvent.Type.DevicePixelRatioChange):
            self._refresh_images()
            self._fit_career_list()
        return handled

    def _refresh_images(self) -> None:
        """Redraw at the current pixel ratio without rebuilding the page or moving focus."""
        ratio = self.devicePixelRatioF()
        if ratio == self._image_ratio:
            return
        self._image_ratio = ratio
        self._draw_brand(ratio)
        self._draw_navigation(ratio)
        for draw in self._page_images:
            draw(ratio)

    def _draw_brand(self, ratio: float) -> None:
        self.brand_symbol.setPixmap(svg_pixmap(
            ASSETS / "branding/woff_mate_symbol_light.svg", _ON_DARK, self._brand_size(), ratio))

    def _draw_navigation(self, ratio: float) -> None:
        for screen, _, icon in SCREENS:
            current = screen == self.destination
            path = ASSETS / f"icons/ui_nav_{icon}_20_{'filled' if current else 'regular'}.svg"
            self.nav_buttons[screen].setIcon(
                QIcon(svg_pixmap(path, _BRASS if current else _ON_DARK, 20, ratio)))

    def _page_image(self, draw: Callable[[float], None]) -> None:
        draw(self.devicePixelRatioF())
        self._page_images.append(draw)

    def show_feed(self, feed: CampaignFeed) -> None:
        """Say whether new flights reach this window; only a problem shows on every page."""
        if feed is self._feed:
            return
        told, self._feed = self._feed, feed
        if feed is CampaignFeed.WATCHING and self._flights is None and self._live is not None:
            self._flights = self._live.flights()
        self._data_class.setText("Reading your campaign…" if feed is CampaignFeed.READING else "")
        self._show_context()
        if feed in _NOT_READING or told in _NOT_READING or self.destination == "SYS-01":
            self._redraw(speak=False)
        if feed in _NOT_READING:
            self._announce(_NOT_READING[feed], urgent=False)

    def refresh(self) -> bool:
        """Show what was stored since, in the same place; False while the career list is open."""
        if self.career.view().isVisible():
            return False
        if self._live is None or self.active_career_id is None:
            return True
        facts = (self.active_career_id, self._live.facts(self.active_career_id))
        if facts != self._facts:
            self._list_careers()
            self._redraw(speak=True)
        elif self.destination == "SYS-01":
            self._redraw(speak=False)  # Only this view tells when a record was updated.
        self._facts = facts
        return self._welcome_back()

    def _welcome_back(self) -> bool:
        """Open the report of the flight that has just landed, unless the reader is using the window.

        False when the database did not answer, so that the next refresh looks again.
        """
        if self._live is None or (self._flights is None and self._feed is not CampaignFeed.WATCHING):
            return True
        known, flights = self._flights, self._live.flights()
        if flights is None:
            return False
        landed = [] if known is None else [mission for mission in flights if mission not in known]
        if len(landed) != 1 or self.isActiveWindow() or self._asking:
            self._flights = flights
            return True  # Several at once come from an import, not from one flight.
        [mission] = landed
        owner = flights[mission]
        _, log = self._live.snapshot("MIS-01", owner)
        place = self.career.findData(owner.value)
        if place < 0 or log.envelope.reason in _NO_ANSWER:
            return False
        if not isinstance(log, MissionsSnapshot) or not log.missions or log.missions[0].mission_id != mission:
            self._flights = flights
            return True  # Not the newest flight of its career.
        if self._live.mission_report(owner, mission) is None:
            return False
        self._known_waiting.setdefault(owner, set())  # Whoever waits after this flight is news.
        self.career.setCurrentIndex(place)
        self.navigate("MIS-01")
        self._open_report(mission)
        opened = self.page.findChild(MissionReportPage)
        if opened is None or not opened.was_read:
            return False  # The page reads the database again, which may have stopped answering.
        self._flights = flights
        return True

    def _redraw(self, speak: bool) -> None:
        """Read the page again without moving the reader: same place, same control."""
        if self._rendered is not None and self._rendered[0] == "detail":
            report, book = self.page.findChild(MissionReportPage), self.page.findChild(ClaimsBookPage)
            if report is not None:
                self._requested = self._report_id = report.mission_id
            elif book is not None:
                self._claims = _ClaimsPlace(book.claim_id) if book.claim_id else _ClaimsPlace(*book.asked)
            elif self.page.findChild(ServiceRecordPage) is not None:
                self._service = True
            elif (aces := self.page.findChild(AcesPage)) is not None:
                self._aces = aces.all_nations
            elif (encounter := self.page.findChild(EncounterPage)) is not None:
                self._encounter = self.destination, encounter.key
            elif (making := self.page.findChild(CareerBookPage)) is not None:
                self._book = making.place
            elif (paper := self.page.findChild(WarWeekPage)) is not None:
                self._week = paper.place
            elif (chart := self.page.findChild(CampaignMapPage)) is not None:
                self._map = chart.place
            else:
                return  # A medal, a paper or a historical pilot; the way back reads the page again.
        focused = self.focusWidget() if self._page_has_focus() else None
        control = self._control(focused) if focused is not None else None
        if focused is not None:
            focused.clearFocus()  # Or the heading would take it, and a screen reader would say so.
        table = self._mission_table()
        top = table.first_shown() if table is not None else None
        opened = (self._report_id, self._claims, self._service, self._aces, self._book, self._map, self._week,
                  self._encounter)
        self._render(focus=False, speak=speak)
        if self.current_snapshot is not None and not _has_payload(self.current_snapshot):
            # The database did not answer; the report or the book returns when it does.
            (self._report_id, self._claims, self._service, self._aces, self._book, self._map,
             self._week, self._encounter) = opened
        table = self._mission_table()
        if table is not None:
            table.show_first(top)
        chart = self.page.findChild(CampaignMapPage)
        if chart is not None:
            chart.return_to_place()
        if control is not None:
            same = [widget for widget in self.page.findChildren(control[0])
                    if widget.isVisibleTo(self) and self._control(widget) == control]
            if same:
                same[0].setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                self._focus_heading()

    def _control(self, widget: QWidget) -> tuple[type[QWidget], str, int]:
        """What makes a control of the page the same one after the page is built again."""
        def name(one: QWidget) -> str:
            if isinstance(one, MissionTable):
                return ""  # Its name counts the missions.
            if isinstance(one, QPushButton) and one.objectName() == "month":
                return one.text()  # Its name counts the entries.
            if isinstance(one, QRadioButton):
                return " ".join(one.text().split())  # That of a goal has a last day, which moves with the campaign.
            return one.accessibleName() or (one.text() if isinstance(one, (QPushButton, QCheckBox)) else "")

        alike = [one for one in self.page.findChildren(type(widget)) if name(one) == name(widget)]
        return type(widget), name(widget), alike.index(widget) if widget in alike else -1

    def _list_careers(self) -> None:
        """Offer the careers known now and keep the one on screen."""
        selector = self.career
        known = [option.pilot_id for option in self.fixtures.careers]
        selector.blockSignals(True)
        selector.clear()
        for owner in known:
            selector.addItem("", owner.value)
        self._name_careers()
        if self.active_career_id in known:
            selector.setCurrentIndex(known.index(self.active_career_id))
        selector.blockSignals(False)
        selector.setToolTip(selector.currentText())
        self._fit_career_list()
        if self.active_career_id not in known:
            self._career_changed(selector.currentIndex())

    def _name_careers(self) -> None:
        """Show full identities; the persistent career ID stays the item value."""
        selector = self.career
        names = [_field_text(option.display_name).casefold() for option in self.fixtures.careers]
        for index, option in enumerate(self.fixtures.careers):
            parts = _career_parts(option, names.count(names[index]) > 1)
            selector.setItemText(index, "".join(parts))
            selector.setItemData(index, parts, _CAREER_PARTS)

    def _describe_careers(self) -> None:
        self._name_careers()
        selector = self.career
        # Long names shorten inside the field instead of widening the window.
        # The list and the tooltip keep the full text.
        selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        selector.installEventFilter(_SelectorPainter(selector))
        selector.view().setTextElideMode(Qt.TextElideMode.ElideRight)
        selector.setToolTip(selector.currentText())
        selector.currentTextChanged.connect(selector.setToolTip)

    def _fit_career_list(self) -> None:
        # Styles without a pop-up list keep it as narrow as the field, which
        # would cut the slot. The final font is known only once shown.
        selector = self.career
        widest = max((selector.fontMetrics().horizontalAdvance(selector.itemText(index))
                      for index in range(selector.count())), default=0)
        selector.view().setMinimumWidth(widest + 40)

    def _return_to_top_on_skip(self) -> None:
        # The skip control already focuses the heading; this also brings it into view.
        self.skip.clicked.connect(self._scroll_to_top)

    def _scroll_to_top(self) -> None:
        self.scroll_area.verticalScrollBar().setValue(0)

    def _nav_button(self, screen: str, title: str, icon: str) -> QPushButton:
        button = QPushButton(title.replace("&", "&&"))
        button.setCheckable(True)
        button.setAccessibleName(title)
        button.setIconSize(QSize(20, 20))
        button.clicked.connect(lambda checked=False, target=screen: self.navigate(target))
        button.installEventFilter(self)
        self.nav_buttons[screen] = button
        return button

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.KeyPress and isinstance(obj, QPushButton) and obj in self.nav_buttons.values():
            from PySide6.QtGui import QKeyEvent
            if isinstance(event, QKeyEvent) and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                items = list(self.nav_buttons.values())
                index = items.index(obj)
                items[(index + (1 if event.key() == Qt.Key.Key_Down else -1)) % len(items)].setFocus()
                return True
        return super().eventFilter(obj, event)

    def navigate(self, screen: str) -> None:
        if screen not in self.nav_buttons:
            raise ValueError("Unknown primary destination")
        self.destination = screen
        self.fixture_state = "ready"
        self.state_picker.blockSignals(True)
        self.state_picker.setCurrentText("ready")
        self.state_picker.blockSignals(False)
        self._render(focus=True)

    def _career_changed(self, index: int) -> None:
        if index < 0:
            return
        selected = PilotId(self.career.itemData(index))
        if selected == self.active_career_id:
            return
        # Clear before updating active identity, including portrait and pending page.
        self._clear_page()
        self.current_snapshot = None
        self.current_case_id = ""
        self._rendered = None
        self._scroll_offsets.clear()
        self._mission_id = self._report_id = self._claims = self._aces = self._book = self._map = self._week = None
        self._service = self._writing = False
        self._diary_page = 0
        self.active_career_id = selected
        self.fixture_state = "ready"
        self.state_picker.blockSignals(True)
        self.state_picker.setCurrentText("ready")
        self.state_picker.blockSignals(False)
        self._render(focus=True)

    def set_fixture_state(self, state: str) -> None:
        if state not in ("ready", "loading", "empty", "missing", "stale/unavailable", "error"):
            raise ValueError("Unknown fixture state")
        self.fixture_state = state
        if self.state_picker.currentText() != state:
            self.state_picker.blockSignals(True)
            self.state_picker.setCurrentText(state)
            self.state_picker.blockSignals(False)
        self._render(focus=False)

    def _page_has_focus(self) -> bool:
        focused = self.focusWidget()
        return focused is not None and self.page.isAncestorOf(focused)

    def _focus_heading(self) -> None:
        self.heading.setFocus(Qt.FocusReason.OtherFocusReason)

    def _retry(self) -> None:
        # The button disappears with the failure, so its focus moves to the heading.
        # Forgetting the earlier position keeps that heading on screen.
        self._scroll_offsets.pop((self.destination, ScreenState.READY), None)
        self.set_fixture_state("ready")
        self._focus_heading()
        self._scroll_to_top()

    def _clear_page(self) -> None:
        focused = self.focusWidget()
        if focused is not None and self._page_has_focus():
            # Otherwise Qt hands the focus to an unrelated control on hide.
            focused.clearFocus()
        self._page_images.clear()
        self._page_parts.clear()
        self.page.drawing = None
        self._arrival = None
        while self.page_layout.count():
            item = self.page_layout.takeAt(0)
            if item is not None and item.widget() is not None:
                widget = item.widget()
                if widget is not None:
                    widget.hide()
                    widget.setParent(None)
                    widget.deleteLater()

    def _place(self, widget: QWidget, gap: str = "space.6", stretch: int = 0) -> None:
        """Add a block to the page and let it follow the content width."""
        self.page_layout.addSpacing(SIZES[gap])
        self.page_layout.addWidget(widget, stretch)
        if isinstance(widget, Adaptive):
            self._page_parts.append(widget)

    def _card(self, title: str, lines: list[str]) -> QWidget:
        sheet = card(title, lines)
        self._place(sheet)
        return sheet

    def _remember_scroll(self) -> None:
        if self._rendered is not None:
            self._scroll_offsets[self._rendered] = self.scroll_area.verticalScrollBar().value()

    def _restore_scroll(self, rendered: tuple[str, ScreenState]) -> None:
        self._rendered = rendered
        # Qt would lay the new page out later; the offset needs its height now.
        for index in range(self.page_layout.count()):
            item = self.page_layout.itemAt(index)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.show()
        self._settle_layout()
        self.scroll_area.verticalScrollBar().setValue(self._scroll_offsets.get(rendered, 0))
        self._follow_diary()

    def _settle_layout(self) -> None:
        self.page_layout.activate()
        QCoreApplication.sendEvent(self.scroll_area, QEvent(QEvent.Type.LayoutRequest))

    def _heading_is_visible(self) -> bool:
        return self.scroll_area.verticalScrollBar().value() <= self.heading.y()

    def _announce(self, message: str, urgent: bool) -> None:
        event = QAccessibleAnnouncementEvent(self, message)
        event.setPoliteness(QAccessible.AnnouncementPoliteness.Assertive if urgent
                            else QAccessible.AnnouncementPoliteness.Polite)
        QAccessible.updateAccessibility(event)

    def _page_header(self, envelope: SnapshotEnvelope, retained: bool, purpose: str | None = None) -> None:
        """Purpose, and in the synthetic catalog how much was read and when."""
        purpose = _PURPOSES.get(self.destination) if purpose is None else purpose
        if not purpose:
            return
        if self._live is not None:
            self._place(HeadingPurpose(self.heading, purpose), gap="border.hairline")
            return
        parts: list[tuple[QWidget, int]] = [(text(purpose), 1)]
        # Without a record, "complete" would describe nothing.
        if self.destination != "DOS-01" and (retained or envelope.state is ScreenState.EMPTY):
            coverage = text(coverage_text(envelope))
            coverage.setWordWrap(False)  # One short line at every supported width.
            parts.append((coverage, 0))
        self._place(Columns(parts, gap="space.1"), gap="space.1")

    def _squadron_title(self, snapshot: SquadronSnapshot) -> str:
        """After a transfer the Dossier may still name the earlier squadron."""
        name = _field_text(snapshot.squadron.display_name) if snapshot.squadron else ""
        return self._period.title(name) if isinstance(self._period, SquadronPeriod) else name

    def _men_of(self, snapshot: Snapshot) -> str | None:
        """The purpose of the Squadron view, with the squadron and the month on the wall."""
        if self._live is None or not isinstance(snapshot, SquadronSnapshot):
            return None
        name, period = self._squadron_title(snapshot), self._period
        if not name:
            return None
        return (f"The men of {name} in {month_name(period.seen_on)}." if isinstance(period, SquadronPeriod)
                else f"The men of {name}.")

    def _run_action(self, action: Action) -> None:
        if action is Action.RETRY:
            self._retry()
        elif action is Action.STATUS:
            self.navigate("SYS-01")
        else:
            self.career.setFocus(Qt.FocusReason.OtherFocusReason)

    def _render(self, focus: bool, speak: bool = True) -> None:
        self._remember_scroll()
        restore_focus = self._page_has_focus()
        self._clear_page()
        self._follow_story()
        case_id, snapshot = self.fixtures.snapshot(self.destination, self.active_career_id, self.fixture_state)
        self.current_snapshot = snapshot
        self.current_case_id = case_id
        envelope = snapshot.envelope
        screen_title = next(label for key, label, _ in SCREENS if key == self.destination)
        detail = self._detail(snapshot)
        if isinstance(detail, _BOOKS):
            screen_title = detail.title
        self.heading = QLabel(screen_title)
        self.heading.setObjectName("heading")
        self.heading.setAccessibleName(f"{screen_title} page heading")
        self.heading.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.page_layout.addWidget(self.heading)
        retained = _has_payload(snapshot)
        self.scenario.setText(" · ".join((self.destination, "Synthetic", case_id,
                                          envelope.state.value, envelope.freshness.value)))
        for screen, button in self.nav_buttons.items():
            button.setChecked(screen == self.destination)
        self._draw_navigation(self.devicePixelRatioF())
        self._tell_who_waits()
        self._engrave_plate()
        self._page_header(envelope, retained, detail.purpose if isinstance(detail, _BOOKS) else
                          self._men_of(snapshot) if detail is None else None)
        requested, self._requested = self._requested, None
        notice = notice_for(self.destination, envelope, retained, synthetic=self._live is None)
        # Any log with records, a retained one included, may lack the requested ID.
        lost = (retained and isinstance(snapshot, MissionsSnapshot) and isinstance(requested, MissionId)
                and all(mission.mission_id != requested for mission in snapshot.missions))
        if lost:
            notice = mission_not_found(notice)
        if detail is not None:
            notice = None  # It speaks of the career's record, not of this pilot or medal.
        if notice is not None:
            self._place(NoticeFrame(notice, self._page_image))
        if self._feed in _NOT_READING:
            self._place(text(_NOT_READING[self._feed]))
        for career in self._not_kept:
            if not (isinstance(detail, PapersPage) and career == self.active_career_id):
                self._place(text(self._loss_text(career)))
        if detail is None and self.destination in ("OPR-01", "MIS-01"):
            self._undated_line(envelope)
        if detail is not None:
            self._arrival = detail
            if isinstance(detail, MissionReportPage) and (waiting := self._waiting(self._story())):
                # After a flight this page opens by itself, and Operations stays out of sight.
                self._place(WaitingCard(waiting, self._open_encounter))
            self._place(detail, stretch=1 if isinstance(detail, CampaignMapPage) else 0)
        elif retained:
            self._told = False
            self._content(snapshot, requested, lost)
        if notice is not None and notice.actions:
            self._place(action_row(notice.actions, self._run_action, self._page_image))
        # The mission log and the map use the free height themselves.
        whole = isinstance(detail, CampaignMapPage) or retained and detail is None and self.destination == "MIS-01"
        self.page_layout.addStretch(0 if whole else 1)
        if envelope.state is ScreenState.ERROR:
            self.page.drawing = COLORS["color.border.dark"]
        elif self.destination == "OPR-01" and envelope.state is ScreenState.READY and not self._told:
            self.page.drawing = COLORS["color.decor.line"]
        self._adapt_page()
        if not self._picture and self._live is not None and any(
                shown.asks_picture for shown in self.page.findChildren(FlightMap)):
            self._picture_due.start()
        # A detail never leaves its scroll position to the page that it replaces.
        self._restore_scroll((self.destination if detail is None else "detail", envelope.state))
        self.scroll_area.setAccessibleName(f"{screen_title} content")
        if focus and self._arrival is not None:
            self._arrive(self._arrival)
            focus = restore_focus = False
        if (focus or restore_focus) and not self._heading_is_visible():
            # The restored position wins; focus stays where its ring can be seen.
            self.scroll_area.setFocus(Qt.FocusReason.OtherFocusReason)
            focus = restore_focus = False
        if focus:
            self.heading.setFocus(Qt.FocusReason.OtherFocusReason)
        if restore_focus and not focus:
            self._focus_heading()
        self._note_row()
        if speak and notice is not None and (lost or envelope.state is not ScreenState.READY):
            # After any focus change, which would otherwise interrupt the speech.
            self._announce(notice.spoken, urgent=envelope.state is ScreenState.ERROR)

    def _read_map_picture(self) -> None:
        """After the page is on screen, since the picture takes a moment to open."""
        data = self._live.map_picture() if self._live is not None else None
        self._picture = MapPicture(data or b"")
        for panel in self.page.findChildren(MissionPanel):
            panel.picture = self._picture or None
        for shown in self.page.findChildren(FlightMap):
            shown.show_picture(self._picture or None)

    def _known_flights(self) -> Flights:
        """What the records add to the lines of the mission log of this career."""
        live, career = self._live, self.active_career_id
        if live is None or career is None:
            return Flights()
        chart = live.campaign_map(career)
        return Flights(live.flight_minutes(career), stamps_of(live.claims_book(career)),
                       {flight.mission_id: flight for flight in chart.flights} if chart is not None else {})

    def _report_of(self, mission_id: MissionId) -> MissionReport | None:
        live, career = self._live, self.active_career_id
        return live.mission_report(career, mission_id) if live is not None and career is not None else None

    def _overview(self, snapshot: OperationsSnapshot) -> None:
        """Operations of a stored career."""
        ready, empty = (snapshot.envelope.state is state for state in (ScreenState.READY, ScreenState.EMPTY))
        flights, recent = self._known_flights(), snapshot.recent_missions
        latest: QWidget | None = NoFlight(lambda: self.navigate("MIS-01")) if ready else None
        if recent:
            latest = LatestFlight(recent[0], self._report_of(recent[0].mission_id), flights,
                                  self._picture or None, self._open_mission_report)
        pilot = None
        if snapshot.pilot is not None and self._live is not None and self.active_career_id is not None:
            notes = self._notes()
            own = next((man for man in (notes.members if notes is not None else None) or () if man.is_own_pilot), None)
            pilot = PilotCard(snapshot.pilot, own.rank_and_role if own is not None else "",
                              snapshot.statistics if not empty else None,
                              self._live.pictures(self.active_career_id).photo, self._page_image)
        board = (LastFlights(recent, flights, self._open_mission_report, lambda: self.navigate("MIS-01"))
                 if recent else None)
        story = self._story() if ready else None
        told = story if story is not None and story.state is not StoryState.UNREADABLE else None
        waiting = self._waiting(told)
        bearing: QWidget | None = None
        if told is not None and told.condition is not None:
            bearing = BearingCard(told.condition, waiting, self._open_encounter)
        elif waiting:
            bearing = WaitingCard(waiting, self._open_encounter)
        self._place(OperationsPage(latest, pilot, board, bearing), gap="space.4")

    def _open_mission(self, mission_id: MissionId) -> None:
        self._requested = mission_id
        self.navigate("MIS-01")

    def _open_diary_entry(self, entry_id: DiaryEntryId) -> None:
        self._requested = entry_id
        self.navigate("JRN-01")

    def _select_mission(self, mission_id: MissionId | None) -> None:
        self._mission_id = mission_id
        self._note_row()

    def _reveal_row(self, table: MissionTable) -> None:
        table.show_selected()
        row = table.selected_rect()
        center = table.mapTo(self.page, row.center())
        self.scroll_area.ensureVisible(0, center.y(), 0, row.height())

    def _arrive(self, target: QWidget) -> None:
        """Bring the record that a link asked for into view and focus it."""
        if isinstance(target, MissionTable):
            self._reveal_row(target)
        else:
            self.scroll_area.ensureWidgetVisible(target, 0, SIZES["space.6"])
        target.setFocus(Qt.FocusReason.OtherFocusReason)

    def _diary(self, log: MissionsSnapshot) -> Diary | None:
        """Linked entries of this career only, or None when the diary cannot be used."""
        if log.envelope.state is not ScreenState.READY:
            return None
        _, diary = self.fixtures.snapshot("JRN-01", self.active_career_id, "ready")
        if (not isinstance(diary, WarDiarySnapshot)
                or diary.envelope.state not in {ScreenState.READY, ScreenState.EMPTY}
                or not self.active_career_id == log.pilot_id == diary.pilot_id):
            return None
        return index_diary(diary.entries)

    def _mission_log(self, snapshot: MissionsSnapshot, requested: bool, lost: bool) -> None:
        ready = self._live is not None and snapshot.envelope.state is ScreenState.READY
        days = (self._live.days_without_flying(self.active_career_id)
                if ready and self._live is not None and self.active_career_id is not None else ())
        log = MissionLog(snapshot.missions, self._diary(snapshot), self._select_mission,
                         self._open_diary_entry, self._open_report if self._live is not None else None, days,
                         self._known_flights(), self._report_of if ready else None,
                         self._open_map if ready else None)
        log.panel.picture = self._picture or None
        if not lost and not log.table.select(self._mission_id):
            log.table.select(snapshot.missions[0].mission_id)
        self._place(log, gap="space.4", stretch=1)
        log.table.verticalScrollBar().valueChanged.connect(self._note_row)
        if requested and not lost:
            self._arrival = log.table

    @staticmethod
    def _openers(*openers: tuple[str, Callable[[], None]]) -> Columns:
        """Side by side, or one below the other when the window is narrow."""
        parts: list[tuple[QWidget, int]] = []
        for caption, opened in openers:
            button = QPushButton(caption)
            button.clicked.connect(lambda checked=False, opened=opened: opened())
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(button)
            line.addStretch(1)
            parts.append((row, 0))
        return Columns([*parts, (QWidget(), 1)], gap="space.4")

    def _latest_mission(self, dossier: PilotDossierSnapshot) -> MissionSummary | None:
        """The dossier has no missions; use the overview only when both describe this career."""
        if dossier.envelope.state is not ScreenState.READY:
            return None
        _, overview = self.fixtures.snapshot("OPR-01", self.active_career_id, "ready")
        if (not isinstance(overview, OperationsSnapshot)
                or overview.envelope.state is not ScreenState.READY
                or not self.active_career_id == dossier.pilot_id == overview.pilot_id):
            return None
        return overview.recent_missions[0] if overview.recent_missions else None

    def _notes(self) -> CareerNotes | None:
        if self._live is None or self.active_career_id is None:
            return None
        return self._live.notes(self.active_career_id)

    def _detail(self, snapshot: Snapshot) -> QWidget | None:
        """The record that a name on this page asked for, shown in place of the page."""
        award, self._award = self._award, None
        report_id, self._report_id = self._report_id, None
        claims, self._claims = self._claims, None
        service, self._service = self._service, False
        aces, self._aces = self._aces, None
        book, self._book = self._book, None
        chart, self._map = self._map, None
        week, self._week = self._week, None
        encounter, self._encounter = self._encounter, None
        writing, self._writing = self._writing, False
        paper_open, self._paper_open = self._paper_open, False
        if (self._live is not None and self.active_career_id is not None
                and isinstance(snapshot, ReportsView) and snapshot.envelope.state is ScreenState.READY):
            if aces is not None:
                return AcesPage(self._live.ace_standing(self.active_career_id, aces), aces,
                                self._choose_aces, lambda: self._close_book(_OPEN_ACES))
            if book is not None:
                return CareerBookPage(read_career(self._live, self.active_career_id, whole=False), book,
                                      self._save_book, lambda: self._close_book(_OPEN_BOOK))
            if week is not None:
                return WarWeekPage(self._live.war_week(self.active_career_id, week.starts_on), self._page_image,
                                   self._choose_week, lambda: self._close_book(_OPEN_WEEK))
        if report_id is not None and isinstance(snapshot, MissionsSnapshot):
            return self._mission_report(snapshot, report_id)
        if (chart is not None and self._live is not None and self.active_career_id is not None
                and isinstance(snapshot, MissionsSnapshot) and snapshot.envelope.state is ScreenState.READY):
            return CampaignMapPage(
                self._live.campaign_map(self.active_career_id), snapshot.missions, chart, self._live.map_picture,
                self._select_mission, self._open_report, lambda: self._close_book(*OPEN_MAP))
        if (self._live is not None and self.active_career_id is not None
                and isinstance(snapshot, PilotDossierSnapshot) and snapshot.envelope.state is ScreenState.READY):
            if claims is not None:
                return ClaimsBookPage(
                    self._live.claims_book(self.active_career_id), lambda: self._close_book(_OPEN_CLAIMS),
                    self._open_mission_report, claims.claim, claims.mission)
            if service:
                return ServiceRecordPage(self._live.service_record(self.active_career_id),
                                         lambda: self._close_book(_OPEN_SERVICE))
        if (writing and isinstance(snapshot, PilotDossierSnapshot)
                and snapshot.envelope.state in (ScreenState.READY, ScreenState.EMPTY)):
            page = self._papers_page()
            if page is not None:
                return page
        if (paper_open and self._live is not None and self.active_career_id is not None
                and isinstance(snapshot, PilotDossierSnapshot)
                and snapshot.envelope.state in (ScreenState.READY, ScreenState.EMPTY)):
            papers = self._papers()
            if papers is not None and papers.items.paper:
                return PaperSheet(papers, self._live.pictures(self.active_career_id).photo, self._page_image,
                                  lambda: self._close_paper(papers))
        # Kept while the database did not answer, it returns only where it was open.
        if (encounter is not None and encounter[0] == self.destination
                and snapshot.envelope.state in (ScreenState.READY, ScreenState.EMPTY)):
            page = self._encounter_page(encounter[1])
            if page is not None:
                return page
        paper_of, self._companion_paper = self._companion_paper, None
        if paper_of is not None and isinstance(snapshot, SquadronSnapshot):
            his = self._member(paper_of)
            if his is not None and his.papers is not None:
                # The game has no photo of him.
                return PaperSheet(his.papers, None, self._page_image, partial(self._close_companion_paper, his),
                                  f"Back to {his.name}" if his.name else "Back to his page")
        companion_id, self._companion_id = self._companion_id, None
        if companion_id is not None and isinstance(snapshot, SquadronSnapshot):
            about = self._companion_page(companion_id)
            if about is not None:
                return about
        profile = self._squadron_profile(snapshot)
        if profile is not None and isinstance(self._period, SquadronPeriod):
            return PilotProfile(
                profile, self._period, self._page_image, lambda: self._close_profile(profile.identifier),
                self._ace_pictures([profile]))
        if (award is None or self._live is None or self.active_career_id is None
                or not isinstance(snapshot, PilotDossierSnapshot)
                or snapshot.envelope.state is not ScreenState.READY):
            return None
        return MedalCard(award.name, date_text(award.awarded_on) if award.awarded_on.value is not None else "",
                         self._live.medal_card(self.active_career_id, award.name), self._page_image,
                         lambda: self._close_card(award))

    def _mission_report(self, log: MissionsSnapshot, mission_id: MissionId) -> QWidget | None:
        """The report with its neighbours in the log, or None when the log no longer has the mission."""
        place = next((index for index, mission in enumerate(log.missions)
                      if mission.mission_id == mission_id), None)
        if place is None or self._live is None or self.active_career_id is None:
            return None
        earlier = log.missions[place + 1].mission_id if place + 1 < len(log.missions) else None
        later = log.missions[place - 1].mission_id if place else None
        return MissionReportPage(
            log.missions[place], self._live.mission_report(self.active_career_id, mission_id),
            self._diary(log), lambda: self._open_mission(mission_id), self._open_report,
            self._open_diary_entry, earlier, later, self._open_claims)

    def _open_report(self, mission_id: MissionId) -> None:
        # The log returns to the mission that was read last.
        self._mission_id = self._report_id = mission_id
        self._requested = mission_id  # A mission that is gone gets the notice of any lost link.
        self._render(focus=True)
        self._scroll_to_top()

    def _open_mission_report(self, mission_id: MissionId) -> None:
        """The report from another view; its way back is the mission log."""
        self._requested = self._mission_id = self._report_id = mission_id
        self.navigate("MIS-01")
        self._scroll_to_top()

    def _open_claims(self, mission_id: MissionId | None = None) -> None:
        self._claims = _ClaimsPlace(mission=mission_id)
        self.navigate("DOS-01")
        self._scroll_to_top()

    def _open_service(self) -> None:
        self._service = True
        self.navigate("DOS-01")
        self._scroll_to_top()

    def _papers(self) -> PilotPapers | None:
        live, career = self._live, self.active_career_id
        return live.papers(career) if live is not None and career is not None else None

    def _papers_page(self) -> PapersPage | None:
        papers, career, keeping = self._papers(), self.active_career_id, self._keeping
        if papers is None or career is None or self._actions is None:
            return None
        draft = self._drafts.get(career)
        page = PapersPage(papers, draft, partial(self._drafts.__setitem__, career),
                          self._keep_papers, self._drop_draft)
        if keeping is not None and keeping.career == career:
            page.wait()
        elif career in self._not_kept:
            page.say(_NOT_KEPT)
        return page

    def _open_papers(self) -> None:
        self._writing = True
        self._render(focus=True)
        self._scroll_to_top()

    def _open_paper(self) -> None:
        self._paper_open = True
        self._render(focus=True)
        self._scroll_to_top()

    def _close_paper(self, papers: PilotPapers) -> None:
        """Back to the dossier, on the paper that was open."""
        self._render(focus=True)
        self._arrive_at_paper(papers)

    def _arrive_at_paper(self, papers: PilotPapers) -> None:
        for name in self.page.findChildren(NameButton):
            if name.accessibleName() == paper_link(papers):
                self._arrive(name)

    def _drop_draft(self) -> None:
        if self.active_career_id is not None:
            self._drafts.pop(self.active_career_id, None)
            self._not_kept.discard(self.active_career_id)
        self._close_book(WRITE, CHANGE)

    def _keep_papers(self, draft: Draft) -> None:
        career = self.active_career_id
        if career is None or self._actions is None:
            return
        self._drafts[career] = draft
        page = self.page.findChild(PapersPage)
        if self._keeping is not None:
            if page is not None:
                page.say("The papers of another pilot are still being saved. Try again in a moment.")
            return
        self._not_kept.discard(career)
        self._keeping = _Keeping(career, self._actions.keep_papers(career.value, *draft))
        if page is not None:
            page.wait()
        self._answered.start()

    def _read_keeping(self) -> None:
        keeping = self._keeping
        if keeping is None or not keeping.result.done():
            return
        self._keeping = None
        page, own = self.page.findChild(PapersPage), keeping.career == self.active_career_id
        if keeping.result.exception() is None and keeping.result.result():
            self._drafts.pop(keeping.career, None)
            if page is not None and own:
                self._close_book(WRITE, CHANGE)
            elif page is not None:
                # It may still say that this save is in progress.
                page.say(_NOT_KEPT if self.active_career_id in self._not_kept else "")
            return
        self._not_kept.add(keeping.career)
        told = _NOT_KEPT if page is not None and own else self._loss_text(keeping.career)
        if page is not None:
            page.say(told)
        else:
            self._redraw(speak=False)
        self._announce(told, urgent=False)

    def _loss_text(self, career: PilotId) -> str:
        names = {one.pilot_id: _field_text(one.display_name) for one in self.fixtures.careers}
        alike = sum(name.casefold() == names.get(career, "").casefold() for name in names.values()) > 1
        name = "".join(part for one in self.fixtures.careers if one.pilot_id == career
                       for part in _career_parts(one, alike)[::2]) or "a pilot"
        return f"What you wrote about {name} was not kept. Open his papers in the Pilot Dossier and save again."

    def _open_aces(self) -> None:
        self._aces = False
        self._render(focus=True)
        self._scroll_to_top()

    def _choose_aces(self, all_nations: bool) -> None:
        """The other list, with the focus on the button that asked for it."""
        self._aces = all_nations
        self._render(focus=False)
        page = self.page.findChild(AcesPage)
        if page is not None:
            self._arrive(page.scopes[all_nations])

    def _open_week(self) -> None:
        self._week = WeekPlace()
        self._render(focus=True)
        self._scroll_to_top()

    def _choose_week(self, place: WeekPlace, later: bool) -> None:
        """Another week, with the focus on the button that asked for it while it still leads somewhere."""
        self._week = place
        self._render(focus=False)
        self._scroll_to_top()
        page = self.page.findChild(WarWeekPage)
        if page is not None and page.earlier is not None and page.later is not None:
            asked, other = (page.later, page.earlier) if later else (page.earlier, page.later)
            self._arrive(asked if asked.isEnabled() else other)

    def _open_map(self) -> None:
        """The map, on the mission selected in the log when it has a place."""
        self._map = MapPlaceShown(self._mission_id, None, self._picture or None)
        self._render(focus=True)
        self._scroll_to_top()

    def _open_book(self) -> None:
        self._book = BookPlace()
        self._render(focus=True)
        self._scroll_to_top()

    def _ask_where(self, name: str) -> str:
        """The file for the book, empty when the player gives up; the system asks before it replaces one."""
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        dialog = QFileDialog(self, "Save the career book", folder, "PDF (*.pdf)")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("pdf")
        dialog.selectFile(name)
        chosen = dialog.selectedFiles() if dialog.exec() else []
        dialog.deleteLater()
        return chosen[0] if chosen else ""

    def _save_book(self) -> None:
        page, owner, live = self.page.findChild(CareerBookPage), self.active_career_id, self._live
        shown = read_career(live, owner, whole=False) if live is not None and owner is not None else None
        if page is None or live is None or owner is None:
            return
        chapters = page.place.chapters
        self._asking = True
        try:
            path = self._ask_where(file_name(shown)) if shown is not None else ""
        finally:
            self._asking = False
        if shown is not None and not path:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            career = read_career(live, owner, whole=True) if shown is not None else None
            if career is None:
                note = "The career could not be read, so no book was saved. Your records were not changed."
            elif write_book(path, career, chapters):
                note = f"Saved: {QDir.toNativeSeparators(path)}"
            else:
                note = "The book could not be saved there. Close the file if it is open, or choose another folder."
        except BookError:
            note = "WoFF Mate could not make this book, so nothing was saved. Your records were not changed."
        finally:
            QApplication.restoreOverrideCursor()
        # New flights may have drawn the page again while the system asked for the file.
        page = self.page.findChild(CareerBookPage)
        if page is not None and self.active_career_id == owner:
            page.say(note)
        elif self._book is not None:
            self._book = self._book._replace(note=note)  # The page returns when the database answers.
        self._announce(note, urgent=False)

    def _close_book(self, *opened_by: str) -> None:
        """Back to the page below, on the button that opened the book."""
        self._render(focus=True)
        for button in self.page.findChildren(QPushButton):
            if button.text() in opened_by and button.isVisibleTo(self):
                self._arrive(button)

    def _squadron_profile(self, snapshot: Snapshot) -> HistoricalPilot | None:
        """Read the squadron period for this page, and the pilot of it whose profile was asked for."""
        requested, self._profile_id = self._profile_id, None
        if (self._live is None or self.active_career_id is None or not isinstance(snapshot, SquadronSnapshot)
                or snapshot.envelope.state not in {ScreenState.READY, ScreenState.EMPTY}):
            return None
        self._period = self._live.squadron_period(self.active_career_id)
        pilots = self._period.pilots if isinstance(self._period, SquadronPeriod) else ()
        return next((pilot for pilot in pilots if pilot.identifier == requested), None)

    def _ace_pictures(self, pilots: Sequence[HistoricalPilot]) -> Mapping[str, bytes]:
        names = tuple(dict.fromkeys(medal.name for pilot in pilots for medal in pilot.medals))
        if not names or self._live is None or self.active_career_id is None:
            return {}
        return self._live.medal_pictures(self.active_career_id, names)

    def _open_profile(self, pilot_id: str) -> None:
        self._profile_id = pilot_id
        self._render(focus=True)
        self._scroll_to_top()

    def _close_profile(self, pilot_id: str) -> None:
        """Back to the list, on the name that was selected."""
        self._render(focus=True)
        for roster in self.page.findChildren(SquadronRoster):
            name = roster.names.get(pilot_id)
            if name is not None:
                self._arrive(name)

    # ── The squadron story ──

    def _story(self) -> CareerStory | None:
        """The story of the career on screen; one of another career is never drawn."""
        if self._live is None or self.active_career_id is None:
            return None
        story = self._live.story(self.active_career_id)
        return story if story is not None and story.career == self.active_career_id else None

    def _member(self, person: str) -> CareerMember | None:
        notes = self._notes()
        members = (notes.members if notes is not None else None) or ()
        return next((member for member in members if person and member.member_id == person), None)

    def _companion_page(self, person: str) -> CompanionPage | None:
        story, member = self._story(), self._member(person)
        companion = next((one for one in story.companions if one.person == person), None) if story else None
        if companion is None and member is None:
            return None
        pictures = (self._live.pictures(self.active_career_id) if self._live is not None
                    and self.active_career_id is not None else DossierPictures(None, {}))
        kit = (items_card(member.papers, None, self._page_image, partial(self._open_companion_paper, person))
               if member is not None and member.papers is not None else None)
        waiting = next((one.key for one in self._waiting(story) if one.person == person), None)
        return CompanionPage(companion, member, lambda: self._close_companion(person), self._page_image,
                             pictures.medals, kit,
                             partial(self._open_encounter, waiting) if waiting is not None else None)

    def _open_companion_paper(self, person: str) -> None:
        self._companion_paper = person
        self._render(focus=True)
        self._scroll_to_top()

    def _close_companion_paper(self, member: CareerMember) -> None:
        """Back to the page of the companion, on the paper that was open."""
        self._open_companion(member.member_id)
        if member.papers is not None:
            self._arrive_at_paper(member.papers)

    def _waiting(self, story: CareerStory | None) -> list[StoryEncounter]:
        """Who wants to talk, where the player can answer."""
        if story is None or self._actions is None:
            return []
        return [encounter for encounter in story.encounters if not encounter.answer]

    def _tell_who_waits(self) -> None:
        """Mark Operations while somebody waits, and call for the player when somebody new does."""
        career, story = self.active_career_id, self._story()
        waiting = self._waiting(story)
        button, title = self.nav_buttons["OPR-01"], next(name for key, name, _ in SCREENS if key == "OPR-01")
        names = ", ".join(f"{encounter.name} wants a word" for encounter in waiting)
        button.setText(f"{title} ({len(waiting)})" if waiting else title)
        button.setAccessibleName(f"{title}. {names}" if waiting else title)
        button.setToolTip(names)
        if career is None or story is None or story.state is StoryState.UNREADABLE:
            return  # A failed reading forgets nobody.
        keys = {encounter.key for encounter in waiting}
        known = self._known_waiting.get(career)
        self._known_waiting[career] = keys
        if known is not None and keys - known:
            QApplication.alert(self)  # The taskbar button asks for attention until the window is used.
            self._announce(names, urgent=False)

    def _encounter_page(self, key: str) -> EncounterPage | None:
        story, talk = self._story(), self._talk
        encounter = next((one for one in story.encounters if one.key == key), None) if story else None
        if encounter is None or self._actions is None:
            return None  # It closed since.
        own = talk if talk is not None and (talk.career, talk.key) == (self.active_career_id, key) else None
        if own is not None and own.worked is not None:
            own.told = True
        # One answer is kept at a time, so nobody else takes one meanwhile.
        return EncounterPage(encounter, partial(self._give_answer, key), self._leave_encounter,
                             talk is not None and talk.worked is None, own is not None and own.worked is False)

    def _open_encounter(self, key: str) -> None:
        if self._talk is not None and self._talk.told:
            self._talk = None  # A failure is told on one visit.
        self._encounter = self.destination, key
        self._render(focus=True)
        self._scroll_to_top()

    def _leave_encounter(self) -> None:
        self._render(focus=True)
        self._scroll_to_top()
        self._focus_heading()

    def _give_answer(self, key: str, number: int) -> None:
        career = self.active_career_id
        if career is None or self._actions is None or (self._talk is not None and self._talk.worked is None):
            return
        self._talk = _Talk(career, key, self._actions.answer(career.value, key, number))
        self._answered.start()
        self._show_encounter(key)

    def _read_talk(self) -> None:
        talk = self._talk
        if talk is None or talk.worked is not None or not talk.result.done():
            return
        talk.worked = talk.result.exception() is None and talk.result.result()
        page = self.page.findChild(EncounterPage)
        if page is not None:
            self._show_encounter(page.key)

    def _show_encounter(self, key: str) -> None:
        self._encounter = self.destination, key
        self._render(focus=False)
        page = self.page.findChild(EncounterPage)
        if page is not None:
            self._arrive(page.said or page)
        else:
            self._focus_heading()  # He no longer waits.

    def _open_companion(self, person: str) -> None:
        if self.destination != "SQD-01":
            self.navigate("SQD-01")
        self._companion_id = person
        self._render(focus=True)
        self._scroll_to_top()

    def _close_companion(self, person: str) -> None:
        """Back to the list, on the name that was selected."""
        self._render(focus=True)
        for roster in self.page.findChildren(SquadronRoster):
            if person in roster.companions:
                self._arrive(roster.companions[person])
        for crew in self.page.findChildren(PeopleCard):
            if person in crew.names:
                self._arrive(crew.names[person])

    def _follow_story(self) -> None:
        """An open card, or what came of a press, stays only while its page does."""
        place = self.destination, self.active_career_id
        if place != self._story_place:
            self._story_place = place
            self._leave_story()

    def _leave_story(self) -> None:
        """What came of an earlier press is told on one visit, the first after the answer."""
        self._story_choice = False
        self._desks = {career: desk for career, desk in self._desks.items()
                       if desk.working or (desk.failure and not desk.told)}
        self._work = {career: work for career, work in self._work.items()
                      if work.worked is None or not work.told}

    def _story_offer(self, story: CareerStory, dossier: bool) -> QWidget | None:
        """The card with which a story begins or changes its rules, or what came of it."""
        career, actions = story.career, self._actions
        if actions is None:
            return None
        work = self._work.get(career)
        if work is not None and work.worked is not None:
            work.told = True
        if work is not None and work.worked:
            day = f" Missions after {day_text(story.begins_after)} will count." if story.begins_after else ""
            return OutcomeCard(f"The story has begun.{day}" if work.begins else
                               "Your story now uses the new rules.")
        working, failed = work is not None and work.worked is None, work is not None and work.worked is False
        begins = work.begins if work is not None else story.state is StoryState.CAN_BEGIN
        if begins and (working or story.state is StoryState.CAN_BEGIN):
            closed, caption = actions.postponed(career.value), "Begin the squadron story"
            made = begin_card(story, self._begin_story, self._decline_story, working, failed)
        elif not begins and (working or story.state is StoryState.NEWER_RULES):
            closed, caption = actions.keeps_rules(career.value), "Use the new story rules"
            made = rules_card(story.gains, self._change_rules, self._decline_rules, working, failed)
        else:
            return None
        if work is None and closed != dossier:
            return None  # The card is in Operations, until the player closes it there.
        if work is None and dossier and not self._story_choice:
            return link_card(caption, self._open_choice)
        return made

    # ── The goal of the pilot ──

    def _goal_card(self, story: CareerStory) -> GoalCard | None:
        goals, career = story.goals, story.career
        if goals is None:
            return None
        if self._actions is None:
            return GoalCard(goals, None) if goals.current is not None else None
        if goals.current is None and not goals.possible and not goals.closed:
            return None
        if career not in self._desks:
            self._desks[career] = _GoalDesk(career, self._draw_goal, self._start_goal)
        desk = self._desks[career]
        desk.told = bool(desk.failure)
        return GoalCard(goals, desk)

    def _draw_goal(self) -> None:
        self._render(focus=False)
        for made in self.page.findChildren(GoalCard):
            self._arrive(made.failure or made)

    def _start_goal(self, desk: _GoalDesk, press: Callable[[StoryActions], Future[bool]]) -> None:
        if desk.working or self._actions is None:
            return
        desk.failure, desk.result = "", press(self._actions)
        self._answered.start()
        self._render(focus=False)

    def _read_goals(self) -> None:
        for career, desk in self._desks.items():
            if desk.result is None or not desk.result.done():
                continue
            worked = desk.result.exception() is None and desk.result.result()
            desk.result, desk.leaving, desk.failure = None, False, "" if worked else desk.pressed
            reading = self._rendered is not None and self._rendered[0] == "detail"
            if career == self.active_career_id and self.destination == "DOS-01" and not reading:
                self._draw_goal()

    def _open_choice(self) -> None:
        self._story_choice = True
        self._render(focus=False)
        for made in self.page.findChildren(ChoiceCard):
            made.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            self._arrive(made)

    def _begin_story(self) -> None:
        if self._actions is not None:
            self._start_work(True, self._actions.begin)

    def _change_rules(self) -> None:
        if self._actions is not None:
            self._start_work(False, self._actions.use_new_rules)

    def _start_work(self, begins: bool, action: Callable[[str, tuple[str, ...]], Future[bool]]) -> None:
        career = self.active_career_id
        running = self._work.get(career) if career is not None else None
        if career is None or self._live is None or (running is not None and running.worked is None):
            return
        self._work[career] = _StoryWork(begins, action(career.value, self._live.squadron_names(career)))
        self._answered.start()
        self._render(focus=False)

    def _read_answers(self) -> None:
        self._read_talk()
        self._read_keeping()
        self._read_goals()
        for career, work in self._work.items():
            if work.worked is not None or not work.result.done():
                continue
            work.worked = work.result.exception() is None and work.result.result()
            reading = self._rendered is not None and self._rendered[0] == "detail"
            # A book or a medal stays open; the way back shows the answer.
            if career == self.active_career_id and self.destination in ("OPR-01", "DOS-01") and not reading:
                self._render(focus=False)
                self._show_answer()
        if (all(work.worked is not None for work in self._work.values())
                and (self._talk is None or self._talk.worked is not None)
                and self._keeping is None and not any(desk.working for desk in self._desks.values())):
            self._answered.stop()

    def _show_answer(self) -> None:
        for done in self.page.findChildren(OutcomeCard):
            self._arrive(done.said)
        for made in self.page.findChildren(ChoiceCard):
            if made.failure is not None:
                self._arrive(made.failure)

    def _decline_story(self) -> None:
        if self._actions is not None and self.active_career_id is not None:
            self._actions.postpone(self.active_career_id.value)
            self._close_choice()

    def _decline_rules(self) -> None:
        if self._actions is not None and self.active_career_id is not None:
            self._actions.keep_rules(self.active_career_id.value)
            self._close_choice()

    def _close_choice(self) -> None:
        self._leave_story()
        self._render(focus=False)
        self._focus_heading()

    def _place_story(self, dossier: bool) -> bool:
        """The story cards of Operations or of the Pilot Dossier; whether there is any."""
        story = self._story()
        if story is None:
            return False
        if story.state is StoryState.UNREADABLE:
            self._place(unreadable_card(self._retry))
            return True
        cards: list[QWidget | None] = [self._story_offer(story, dossier)]
        if dossier and story.state is StoryState.NO_DATE and self._actions is not None:
            cards.append(no_date_card())
        if dossier and (story.condition is not None or story.traits):
            cards.append(DossierStoryCard(story.condition, story.traits))
        if dossier:
            cards.append(self._goal_card(story))
        if not dossier and story.changes:
            cards.append(SinceCard(story, lambda: self.navigate("DOS-01"), self._open_companion))
        shown = [made for made in cards if made is not None]
        for made in shown:
            self._place(made)
        return bool(shown)

    def _open_card(self, award: Decoration) -> None:
        self._award = award
        self._render(focus=True)
        self._scroll_to_top()

    def _close_card(self, award: Decoration) -> None:
        """Back to the dossier, on the medal that was selected."""
        self._render(focus=True)
        for name in self.page.findChildren(NameButton):
            if name.accessibleName() == card_name(_award_caption(award)):
                self._arrive(name)

    def _undated_line(self, envelope: SnapshotEnvelope) -> None:
        """Name the flights that no list can place, instead of leaving them out in silence."""
        notes = self._notes()
        count = notes.undated_missions if notes is not None else None
        if count:
            subject, them = ("mission has", "it") if count == 1 else ("missions have", "them")
            self._place(text(f"{count} recorded {subject} no complete date and time, "
                             f"so the mission log cannot list {them}."))
        elif (count is None and self._live is not None
              and any(warning.code is WarningCode.PARTIAL_RECORD for warning in envelope.warnings)):
            self._place(text("Some recorded missions cannot be listed."))

    def _decorations(self, pictures: DossierPictures) -> list[QWidget] | None:
        """Stored awards with their dates and pictures, or None when this source has no such record."""
        notes = self._notes()
        if notes is None:
            return None
        if notes.decorations is None:
            return [text("Could not be read. Your records were not changed.")]
        return [decoration(award.name, _award_caption(award), pictures.medals.get(award.name), self._page_image,
                           partial(self._open_card, award) if award.name in pictures.cards else None)
                for award in notes.decorations]

    def _mission_titles(self) -> dict[MissionId, str]:
        """Titles for the diary of a stored career, whose mission IDs mean nothing to a reader."""
        _, log = self.fixtures.snapshot("MIS-01", self.active_career_id, "ready")
        if not isinstance(log, MissionsSnapshot):
            return {}
        return {mission.mission_id: _field_text(mission.title) for mission in log.missions}

    def _find_diary_page(self, entries: tuple[DiaryEntryView, ...], requested: _Record | None) -> None:
        """Turn to the page of the requested entry, or stay on the one last read."""
        for index, entry in enumerate(entries):
            if entry.diary_entry_id == requested:
                self._diary_page = index // DIARY_PAGE
        self._diary_page = min(self._diary_page, max(0, len(entries) - 1) // DIARY_PAGE)

    def _written_diary(self, diary: WarDiarySnapshot, requested: _Record | None) -> None:
        self._find_diary_page(diary.entries, requested)
        live, career = self._live, self.active_career_id
        claims = live.claims_book(career) if live is not None and career is not None else None
        page = DiaryPage(diary.entries, self._diary_page, self._mission_titles() if live is not None else None,
                         stamps_of(claims), self._open_mission_report if live is not None else None,
                         self._open_month)
        self._place(page)
        if isinstance(requested, DiaryEntryId):
            self._arrival = page.entry(requested)
        self._diary_pager(len(diary.entries))

    def _open_month(self, first: DiaryEntryId) -> None:
        """Bring the month that begins with this entry to the top of the window."""
        self._open_diary_entry(first)
        page = self.page.findChild(DiaryPage)
        top = page.month_top(first) if page is not None else None
        if page is not None and top is not None:
            self._settle_layout()
            self._follow_diary()  # The list of months may make a short page taller.
            QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            self._settle_layout()
            self.scroll_area.verticalScrollBar().setValue(page.y() + top - SIZES["space.4"])
            self._follow_diary()
            page.pick(first)

    def _note_history(self, shown: bool) -> None:
        self._history_read = self.active_career_id if shown else None

    def _follow_diary(self) -> None:
        page = self.page.findChild(DiaryPage) if self.destination == "JRN-01" else None
        if page is not None:
            page.follow(self.scroll_area.verticalScrollBar().value() - page.y(), self.scroll_area.viewport().height(), page.y())

    def _diary_pager(self, total: int) -> None:
        if total <= DIARY_PAGE:
            return
        first = self._diary_page * DIARY_PAGE
        last = min(first + DIARY_PAGE, total)
        self._place(text(f"Entries {first + 1} to {last} of {total}."))
        for label, step, offered in (("Previous entries", -1, first > 0), ("Next entries", 1, last < total)):
            if offered:
                button = QPushButton(label)
                button.clicked.connect(lambda checked=False, by=step: self._turn_diary(by))
                self._place(button, gap="space.2")

    def _turn_diary(self, step: int) -> None:
        self._diary_page += step
        self._render(focus=False)
        self._scroll_to_top()
        self._focus_heading()

    def _content(self, snapshot: Snapshot,
                 requested: _Record | None, lost: bool) -> None:
        # An empty view shows only the supplied identity, whatever else the contract holds.
        empty = snapshot.envelope.state is ScreenState.EMPTY
        if isinstance(snapshot, OperationsSnapshot):
            shown = (snapshot.pilot is not None or snapshot.recent_missions
                     or snapshot.envelope.state is ScreenState.READY)
            if shown and self._live is not None:
                self._overview(snapshot)
            elif shown:
                self._place(OperationsCard(snapshot, self._open_mission, lambda: self.navigate("MIS-01")))
            if snapshot.statistics is not None and not empty and self._live is None:
                self._place(operations_statistics(snapshot.statistics))
            if snapshot.envelope.state is ScreenState.READY:
                self._told = self._place_story(dossier=False) or self._live is not None
        elif isinstance(snapshot, PilotDossierSnapshot):
            pictures = (self._live.pictures(self.active_career_id)
                        if self._live is not None and self.active_career_id is not None else DossierPictures(None, {}))
            if snapshot.pilot is not None:
                papers = self._papers()
                writable = (papers is not None and self._actions is not None
                            and snapshot.envelope.state in (ScreenState.READY, ScreenState.EMPTY))
                biography = papers.biography.strip() if papers is not None else ""
                self._place(IdentityCard(snapshot, snapshot.pilot,
                                         self.current_case_id == "pilot-ready", self._page_image,
                                         coverage=self._live is None, photo=pictures.photo,
                                         papers=papers_fields(papers) if papers is not None else (),
                                         insignia=rank_card(papers.insignia, papers.rank_now, self._page_image) if papers is not None else None,
                                         change=link(CHANGE if biography else WRITE, self._open_papers)
                                         if writable else None))
                kit = (items_card(papers, pictures.photo, self._page_image, self._open_paper)
                       if papers is not None else None)
                if kit is not None:
                    self._place(kit)
                if biography:
                    self._place(BiographyCard(biography))
            memorial = (self._live.memorial(self.active_career_id)
                        if self._live is not None and self.active_career_id is not None else None)
            if memorial is not None:
                self._place(MemorialCard(memorial))
            elif self._live is not None and snapshot.pilot is not None and snapshot.pilot.status.value in DEAD:
                self._place(UnreadMemorialCard(self._retry))
            if snapshot.statistics is not None and not empty:
                self._place(dossier_statistics(snapshot.statistics))
            if self._live is not None and snapshot.envelope.state is ScreenState.READY:
                self._place(self._openers((_OPEN_SERVICE, self._open_service), (_OPEN_CLAIMS, self._open_claims)), gap="space.4")
            if snapshot.envelope.state is ScreenState.READY:
                self._place_story(dossier=True)
            if snapshot.envelope.state is ScreenState.READY:
                self._place(dossier_footer(self._latest_mission(snapshot), self._open_mission,
                                           self._decorations(pictures)))
        elif isinstance(snapshot, MissionsSnapshot):
            if isinstance(requested, MissionId):
                self._mission_id = None if lost else requested
            self._mission_log(snapshot, isinstance(requested, MissionId), lost)
        elif isinstance(snapshot, SquadronSnapshot):
            if self._live is not None:
                notes, period = self._notes(), self._period
                story = self._story()
                told = story if story is not None and story.is_told else None
                rows, remarks = squadron_roster(notes.members if notes else None, period, told)
                if told is not None:
                    remarks.append(TOWARD_NOTE)
                pictures = (self._live.pictures(self.active_career_id)
                            if self.active_career_id is not None else DossierPictures(None, {}))
                aces = self._ace_pictures(period.pilots if isinstance(period, SquadronPeriod) else ())
                own = tuple(award.name for award in (notes.decorations if notes else None) or ())
                self._place(SquadronRoster([row._replace(photo=pictures.photo, medals=own) if row.own else row
                                            for row in rows], remarks,
                                           self._open_profile, self._open_companion,
                                           self._page_image, {**aces, **pictures.medals}), gap="space.4")
                if told is not None and told.squadron is not None:
                    self._place(SquadronCard(told.squadron))
                if told is not None:
                    self._place(GroundCrewCard([one for one in told.companions if one.fictional],
                                               self._open_companion))
                    if men := [one for one in told.companions if one.from_flights]:
                        self._place(FlightCard(men, self._open_companion))
                elif story is not None and story.state is StoryState.UNREADABLE:
                    self._place(unreadable_card(self._retry))
                self._place(SquadronHistory(
                    self._squadron_title(snapshot), period, self._page_image,
                    self._history_read == self.active_career_id, self._note_history))
                return
            if snapshot.squadron:
                self._card("Squadron", [_field_text(snapshot.squadron.display_name)])
            for member in snapshot.members:
                self._card(_field_text(member.display_name), [
                    f"Role: {_field_text(member.role)} · Transfer status: {_field_text(member.transfer_status)}"])
        elif isinstance(snapshot, WarDiarySnapshot):
            self._written_diary(snapshot, requested)
        elif isinstance(snapshot, ReportsView) and self._live is not None:
            figures = self._live.figures(self.active_career_id) if self.active_career_id is not None else None
            if figures is None:
                self._place(text("Could not be read. Your records were not changed."))
            else:
                parts = statistics_report(figures)
                row = self._openers((_OPEN_WEEK, self._open_week), (_OPEN_ACES, self._open_aces),
                                    (_OPEN_BOOK, self._open_book))
                # After the claims, and before the tables of the missions.
                for part in (*parts[:-2], row, *parts[-2:]):
                    self._place(part)
        elif isinstance(snapshot, ReportsView):
            for report in snapshot.reports:
                self._card(_field_text(report.title), [_field_text(report.summary)])
        elif isinstance(snapshot, SystemStatusSnapshot):
            if snapshot.profile:
                self._card("Read-only profile", [_field_text(snapshot.profile),
                    "Live installation, database, watchdog and last sync: Not available in P0."]
                    if self._live is None else
                    [_field_text(snapshot.profile),
                     f"Newest career update. {observed_text(snapshot.envelope)}",
                     _FEED_STATUS[self._feed]])
            for diagnostic in snapshot.diagnostics:
                self._card("Diagnostic", [diagnostic.message])
