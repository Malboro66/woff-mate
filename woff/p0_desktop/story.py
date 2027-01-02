"""The squadron story on ruled paper: its cards, and the page of a companion.

Specification: docs/ui/rpg-story-screens.md. Everything here is already decided by the views.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from textwrap import fill
from typing import Protocol

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QGuiApplication,
    QPainter,
    QPaintEvent,
    QPen,
    QTextBlockFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..career_views import (
    CareerMember,
    CareerStory,
    CompanionStory,
    HeldTrait,
    OpenGoal,
    PilotCondition,
    PilotGoals,
    SquadronSpirits,
    StoryBand,
    StoryChange,
    StoryEncounter,
    StoryGoal,
)
from ..ui_theme import COLORS, SIZES
from .encounter_lines import CLOSED, lines_of
from .formatting import date_text, day_text
from .items import ItemsCard, beside_rank, rank_card
from .painting import PaperCard, theme_font
from .story_text import (
    ABSENT,
    FOOTNOTE,
    FROM_FLIGHTS,
    GOAL_CLOSED,
    GOALS,
    LEAVE_FREE,
    LEAVE_LATER,
    NO_DATE,
    SCALES,
    SET_HIMSELF,
    UNREADABLE,
    WEIGHT,
    WHAT_TO_DO,
    change_lines,
    condition_sentence,
    descriptors_text,
    familiarity_text,
    last_day_text,
    memory_lines,
    men_text,
    progress_lines,
    regard_sentence,
    role_text,
    scale_name,
    squadron_sentence,
    trait_sentence,
)
from .widgets import (
    MEDIUM,
    Columns,
    Field,
    ImageHook,
    NameButton,
    Prose,
    link,
    medal_line,
    pad,
    text,
)

_NAMELESS = "Name not available"

RULE = SIZES["size.rule"]
SHOWN_CHANGES = 3
_BLANK = SIZES["space.3"]
_NARROW_GOAL = 32
"""The characters in a line of a goal when space is short."""


def _high_contrast() -> bool:
    hints = QGuiApplication.styleHints()  # Without a name, it would be gone before the answer.
    return hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast


class RuledText(Prose):
    """Wrapped text whose lines stand on the lines of the paper."""

    def __init__(self, value: str, style: str) -> None:
        super().__init__(value)
        self.setObjectName(style)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def _break_words(self) -> bool:
        changed = super()._break_words()
        document = self.findChild(QTextDocument)
        if document is None or document.firstBlock().blockFormat().lineHeight() == RULE:
            return changed
        lines = QTextBlockFormat()
        lines.setLineHeight(RULE, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(lines)
        return True

    def heightForWidth(self, width: int) -> int:
        """Whole lines of the paper, whatever the font needs."""
        return max(1, round(super().heightForWidth(width) / RULE)) * RULE

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(hint.width(), self.heightForWidth(hint.width()))

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), RULE)


def ruled(value: str, style: str = "paper") -> RuledText:
    return RuledText(value, style)


def _on_line(button: QPushButton) -> QWidget:
    """A link or a name in a place as high as its lines; the theme decides the height of the button itself."""
    height = RULE * (button.text().count("\n") + 1)
    button.setMaximumHeight(height)
    place = QWidget()
    place.setFixedHeight(height)
    layout = QHBoxLayout(place)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(button)
    layout.addStretch(1)
    return place


def _empty_line() -> QWidget:
    line = QWidget()
    line.setFixedHeight(RULE)
    return line


class RuledColumns(Columns):
    """Columns that leave one empty line between their parts when they are stacked."""

    def __init__(self, parts: Sequence[tuple[QWidget, int]], below: int, columns: int = 0) -> None:
        """With fewer parts than ``columns``, the places that are left stay empty."""
        self._empty = [QWidget() for _ in range(columns - len(parts))]
        super().__init__([*parts, *((place, 1) for place in self._empty)], below=below)

    def adapt(self, width: int) -> None:
        super().adapt(width)
        stacked = width < self._below
        self._box.setSpacing(RULE if stacked else SIZES["space.6"])
        for place in self._empty:
            place.setVisible(not stacked)


def _stack(*parts: QWidget | None) -> QWidget:
    column = QWidget()
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    for part in parts:
        if part is not None:
            layout.addWidget(part)
    layout.addStretch(1)
    return column


class RuledCard(PaperCard):
    """A page of the notebook. It says that this is the WoFF Mate story and not the game record."""

    def __init__(self, title: str, heading: bool = True) -> None:
        super().__init__()
        self.setObjectName("ruled")
        self.setAccessibleName(title)
        self._sheet = QVBoxLayout(self)
        pad(self._sheet)
        self._sheet.setSpacing(0)
        self._columns: list[Columns] = []
        if heading:
            self.add(ruled(title, "paperTitle"))

    def add(self, part: QWidget) -> None:
        self._sheet.addWidget(part)
        if isinstance(part, Columns):
            self._columns.append(part)

    def blank(self) -> None:
        self._sheet.addSpacing(RULE)

    def footnote(self) -> None:
        self.add(ruled(FOOTNOTE, "paperMuted"))

    def adapt(self, width: int) -> None:
        for part in self._columns:
            part.adapt(width)

    def paintEvent(self, event: QPaintEvent) -> None:
        focused = self.hasFocus()
        width = SIZES["border.focus" if focused else "border.hairline"]
        inset, radius = width / 2, SIZES["radius.card"]
        painter = QPainter(self)
        painter.setBrush(QColor(COLORS["color.surface.paper-raised"]))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(COLORS["color.focus.inner" if focused else "color.border.paper"]), width))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), radius, radius)
        if not _high_contrast():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            line = QColor(COLORS["color.decor.rule"])
            for y in range(SIZES["space.6"] + RULE - 1, self.height() - width, RULE):
                painter.fillRect(width, y, self.width() - 2 * width, SIZES["border.hairline"], line)
        painter.end()


class Scale(QLabel):
    """All the words of a state in their order, with the current one marked. It is one item to read."""

    def __init__(self, caption: str, words: tuple[str, ...], current: str) -> None:
        super().__init__()
        self.words, self.current = words, current
        self.setAccessibleName(scale_name(caption, words, current))
        self._marked = theme_font("type.heading-2", heading=True)
        self._quiet = theme_font("type.small")
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _width(self, word: str) -> int:
        return QFontMetrics(self._marked if word == self.current else self._quiet).horizontalAdvance(word)

    def places(self, width: int) -> list[tuple[str, int, int]]:
        """Each word with its position and line; a line breaks only between words."""
        found, x, line = [], 0, 0
        for word in self.words:
            if x and x + self._width(word) > width:
                x, line = 0, line + 1
            found.append((word, x, line))
            x += self._width(word) + _BLANK
        return found

    def heightForWidth(self, width: int) -> int:
        return (self.places(width)[-1][2] + 1) * RULE

    def sizeHint(self) -> QSize:
        width = sum(self._width(word) + _BLANK for word in self.words)
        return QSize(width, RULE)

    def minimumSizeHint(self) -> QSize:
        return QSize(max(self._width(word) for word in self.words), RULE)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        for word, x, line in self.places(self.width()):
            marked = word == self.current
            painter.setFont(self._marked if marked else self._quiet)
            painter.setPen(QColor(COLORS["color.text.ink" if marked else "color.text.muted-ink"]))
            bottom = (line + 1) * RULE
            painter.drawText(QPointF(x, bottom - SIZES["space.2"]), word)
            if marked:
                painter.fillRect(x, bottom - SIZES["space.1"], self._width(word), SIZES["border.marker"],
                                 QColor(COLORS["color.selection.paper"]))
        painter.end()


def _sentences(lines: Sequence[str | None], style: str = "paper") -> list[QWidget]:
    return [ruled(line, style) for line in lines if line]


# ── Beginning the story, and moving it to newer rules ──


class ChoiceCard(RuledCard):
    """An explanation with two buttons, and what came of an earlier press."""

    def __init__(self, title: str, lines: Sequence[str], accept: str, decline: str,
                 on_accept: Callable[[], None], on_decline: Callable[[], None],
                 working: str = "", failure: str = "") -> None:
        super().__init__(title)
        for line in lines:
            self.add(ruled(line))
        self.failure = outcome(failure) if failure else None
        if self.failure is not None:
            self.add(self.failure)
        row = QWidget()
        row.setFixedHeight(2 * RULE)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.3"])
        for caption, action in ((working or accept, on_accept), (decline, on_decline)):
            button = QPushButton(caption)
            button.setEnabled(not working)
            button.clicked.connect(lambda checked=False, run=action: run())
            layout.addWidget(button)
        layout.addStretch(1)
        self.add(row)


def outcome(said: str) -> RuledText:
    """What came of a press. It takes the focus once; Tab goes on from it."""
    label = ruled(said, "paperStrong")
    label.setAccessibleName(said)
    label.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    return label


class OutcomeCard(RuledCard):
    def __init__(self, said: str) -> None:
        super().__init__("The squadron story", heading=False)
        self.said = outcome(said)
        self.add(self.said)


def begin_card(story: CareerStory, begin: Callable[[], None], decline: Callable[[], None],
               working: bool, failed: bool) -> ChoiceCard:
    day = day_text(story.begins_after) if story.begins_after is not None else ""
    return ChoiceCard(
        "Begin the squadron story",
        [f"After {day}, your companions remember what happens and form their own opinion of you. Your "
         "mechanic and the squadron adjutant join them. WoFF Mate creates those two, because the game does "
         "not record ground crew.",
         "Missions up to that date stay in your record, but nobody will remember them.",
         "Once begun, the story stays with this career."],
        "Begin the story", "Not now", begin, decline, "Beginning…" if working else "",
        "The story did not begin. Your records were not changed." if failed else "")


NEW_RULES: Mapping[str, str] = {
    "grief": "From now on, losing a companion who was close to you weighs on you for longer. Others mourn him too, "
             "and may come to talk to you about him.",
    "squadron": "From now on, the squadron has spirits of its own. Losses lower them, victories raise them, and some "
                "of what you say to the men counts too.",
    "goals": "From now on, you can set your pilot a goal. What comes of it counts for his spirits.",
}


def rules_card(gains: Sequence[str], accept: Callable[[], None], decline: Callable[[], None],
               working: bool, failed: bool) -> ChoiceCard:
    return ChoiceCard(
        "The squadron story has new rules",
        ["WoFF Mate can replay your story with them. What happened stays the same, but your condition and "
         "what your companions think of you may change. A backup is made first.",
         *(NEW_RULES[name] for name in gains)],
        "Use the new rules", "Keep the current rules", accept, decline, "Changing…" if working else "",
        "The rules were not changed. Your story is as it was." if failed else "")


def unreadable_card(retry: Callable[[], None]) -> RuledCard:
    sheet = RuledCard("The squadron story", heading=False)
    sheet.add(ruled(UNREADABLE))
    sheet.add(_on_line(link("Try again", retry)))
    return sheet


def link_card(caption: str, action: Callable[[], None]) -> RuledCard:
    sheet = RuledCard("The squadron story", heading=False)
    sheet.add(_on_line(link(caption, action)))
    return sheet


def no_date_card() -> RuledCard:
    sheet = RuledCard("The squadron story", heading=False)
    sheet.add(ruled(NO_DATE))
    return sheet


# ── Encounters ──


def _quoted(said: str) -> str:
    return f"\u201c{said}\u201d"


class WaitingCard(RuledCard):
    """Who wants to talk to the pilot. There are at most three."""

    def __init__(self, waiting: Sequence[StoryEncounter], hear: Callable[[str], None]) -> None:
        titles = [f"{encounter.name} wants a word" for encounter in waiting]
        super().__init__(". ".join(titles), heading=False)
        self.buttons: dict[str, QPushButton] = {}
        parts = []
        for title, encounter in zip(titles, waiting, strict=True):
            button = self._hear(encounter, hear)
            role = ruled(role_text(encounter), "paperMuted") if encounter.role else None
            parts.append((_stack(ruled(title, "paperTitle"), role, _in_row(button)), 1))
        self.add(RuledColumns(parts, MEDIUM, SHOWN_CHANGES))
        self.blank()
        self.footnote()

    def _hear(self, encounter: StoryEncounter, hear: Callable[[str], None]) -> QPushButton:
        button = QPushButton("Hear him")
        button.setAccessibleName(f"Hear {encounter.name}")
        button.clicked.connect(lambda: hear(encounter.key))
        self.buttons[encounter.key] = button
        return button


class BearingCard(WaitingCard):
    """The condition of the pilot in a narrow column, and below it who wants a word."""

    def __init__(self, condition: PilotCondition, waiting: Sequence[StoryEncounter],
                 hear: Callable[[str], None]) -> None:
        RuledCard.__init__(self, "How you are bearing up")
        self.setAccessibleName(". ".join(["How you are bearing up", *(f"{one.name} wants a word" for one in waiting)]))
        self.buttons = {}
        for state in condition_states(condition):
            self.add(state)
        self._sheet.addStretch(1)
        for encounter in waiting:
            self.blank()
            title = f"{encounter.name} wants a word"
            role = ruled(role_text(encounter), "paperMuted") if encounter.role else None
            row = Columns([(_stack(ruled(title, "paperStrong"), role), 1), (self._hear(encounter, hear), 0)],
                          gap="space.3", below=0)
            self.add(row)
        self.footnote()


def _in_row(*buttons: QPushButton) -> QWidget:
    row = QWidget()
    row.setFixedHeight(2 * RULE)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SIZES["space.3"])
    for button in buttons:
        layout.addWidget(button)
    layout.addStretch(1)
    return row


class EncounterPage(QWidget):
    """One encounter: what he says, and the answers or what came of the one given."""

    def __init__(self, encounter: StoryEncounter, answer: Callable[[int], None], leave: Callable[[], None],
                 working: bool = False, failed: bool = False) -> None:
        super().__init__()
        self.key = encounter.key
        self.setAccessibleName(f"{encounter.name} wants a word")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.answers: list[QPushButton] = []
        self.said: RuledText | None = None
        """What the focus goes to after an answer: his reply, or that it was not kept."""
        lines = lines_of(encounter.encounter, encounter.role)
        sheet = RuledCard(self.accessibleName(), heading=False)
        sheet.add(ruled(encounter.name, "paperHeading"))
        if encounter.role:
            sheet.add(ruled(role_text(encounter), "paperMuted"))
        sheet.blank()
        opening = lines.openings[encounter.opening - 1].replace("{name}", encounter.about)
        sheet.add(ruled(_quoted(opening)))
        sheet.blank()
        if encounter.answer:
            reply = lines.replies[encounter.answer - 1]
            if encounter.own_way:
                reply = lines.own_way.get(encounter.answer, reply)
            sheet.add(ruled("You", "paperMuted"))
            sheet.add(ruled(_quoted(lines.answers[encounter.answer - 1])))
            sheet.blank()
            sheet.add(ruled(encounter.name, "paperMuted"))
            self.said = outcome(_quoted(reply))
            sheet.add(self.said)
        else:
            self._offer(sheet, encounter, lines.answers, answer, working)
        if failed and not encounter.answer:
            self.said = outcome("Your answer was not kept. Your records were not changed.")
            sheet.add(self.said)
        if encounter.answer:
            button = QPushButton("Go on")
            button.clicked.connect(lambda: leave())
            sheet.add(_in_row(button))
        else:
            sheet.add(_on_line(link("Not now", leave)))
        sheet.blank()
        sheet.footnote()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(sheet)

    def _offer(self, sheet: RuledCard, encounter: StoryEncounter, answers: Sequence[str],
               answer: Callable[[int], None], working: bool) -> None:
        sheet.add(ruled("Your answer is final." if not working else "He is listening\u2026", "paperMuted"))
        for number, said in enumerate(answers, start=1):
            if mark := encounter.closed[number - 1]:
                sheet.add(ruled(_quoted(said), "paperMuted"))
                sheet.add(ruled(CLOSED[mark], "paperMuted"))
                continue
            button = QPushButton(_quoted(said))
            button.setAccessibleName(f"Answer: {said}")
            button.clicked.connect(lambda checked=False, number=number: answer(number))
            button.setEnabled(not working)
            self.answers.append(button)
            sheet.add(_in_row(button))


# ── Operations ──


class SinceCard(RuledCard):
    """What the last flying day changed: at most three changes, and the rest on request."""

    def __init__(self, story: CareerStory, open_dossier: Callable[[], None],
                 open_companion: Callable[[str], None]) -> None:
        super().__init__("Since your last flight")
        people = {companion.person: companion for companion in story.companions}

        def told(change: StoryChange) -> QWidget:
            companion = people.get(change.person)
            title, said = change_lines(change, companion.name if companion is not None else "")
            head: QWidget = ruled(title, "paperStrong")
            if companion is not None:
                person = companion.person
                name = NameButton(title, f"{title}. Page of {companion.name}", lambda: open_companion(person))
                name.setProperty("strong", "true")
                head = _on_line(name)
            role = (ruled(role_text(companion), "paperMuted")
                    if companion is not None and companion.fictional else None)
            return _stack(head, role, ruled(said) if said else None)

        def row(changes: Sequence[StoryChange]) -> RuledColumns:
            return RuledColumns([(told(change), 1) for change in changes], MEDIUM, SHOWN_CHANGES)

        self.add(row(story.changes[:SHOWN_CHANGES]))
        rest = story.changes[SHOWN_CHANGES:]
        self._rest = [part for start in range(0, len(rest), SHOWN_CHANGES)
                      for part in (_empty_line(), row(rest[start:start + SHOWN_CHANGES]))]
        for part in self._rest:
            self.add(part)
            part.hide()
        self.blank()
        if rest:
            noun = "change" if len(rest) == 1 else "changes"
            self._more = _on_line(link(f"See {len(rest)} more {noun}", self._open_rest))
            self.add(self._more)
        self.add(_on_line(link("See how you are bearing up", open_dossier)))
        self.footnote()

    def _open_rest(self) -> None:
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._more.hide()
        for part in self._rest:
            part.show()


# ── Pilot Dossier ──


def condition_states(condition: PilotCondition) -> list[QWidget]:
    """Body, spirits and nerves, each on its scale with the causes below."""
    states = (("Body", "fatigue", condition.fatigue), ("Spirits", "morale", condition.morale),
              ("Nerves", "stress", condition.stress))
    mourning = f"You are mourning {condition.mourning}." if condition.mourning else None
    return [_stack(ruled(caption, "paperMuted"), Scale(caption, SCALES[state], shown.band),
                   *_sentences([mourning if state == "morale" else None,
                                WEIGHT.get(condition.squadron) if state == "morale" else None,
                                *(condition_sentence(cause) for cause in shown.causes)]))
            for caption, state, shown in states]


class GoalActs(Protocol):
    """What the window does for the card of the goal, and what it remembers between two drawings."""

    @property
    def chosen(self) -> str:
        """The goal marked in the list."""
        ...

    @property
    def leaving(self) -> bool:
        """Whether the player was asked to confirm that he gives up."""
        ...

    @property
    def working(self) -> bool: ...

    @property
    def failed(self) -> bool: ...

    def choose(self, name: str) -> None: ...

    def set_goal(self, name: str) -> None: ...

    def ask(self) -> None: ...

    def keep(self) -> None: ...

    def give_up(self, key: str) -> None: ...


class DossierStoryCard(RuledCard):
    """The condition of the pilot, while there is one to follow, and what he is known for."""

    def __init__(self, condition: PilotCondition | None, traits: Sequence[HeldTrait]) -> None:
        known = "What you are known for" if condition is not None else "What you were known for"
        super().__init__("How you are bearing up" if condition is not None else known)
        if condition is not None:
            self.add(RuledColumns([(state, 1) for state in condition_states(condition)], below=MEDIUM))
            if traits:
                self.blank()
                self.add(ruled(known, "paperTitle"))
        for start in range(0, len(traits), 2):
            if start:
                self.blank()
            pair = [(_stack(ruled(trait.trait, "paperStrong"), *_sentences([trait_sentence(trait)])), 1)
                    for trait in traits[start:start + 2]]
            self.add(RuledColumns(pair, MEDIUM, 2))
        self.blank()
        self.footnote()


class _GoalRow(Columns):
    """A goal that can be marked, and its last day beside it, or right below it when space is short."""

    def __init__(self, goal: StoryGoal) -> None:
        self._name = GOALS[goal.name]
        self.choice = QRadioButton(self._name)
        self.choice.setAccessibleName(f"{self._name}. {last_day_text(goal)}")
        # The theme of the system may write in white, which the paper would hide.
        self.choice.setStyleSheet(f"color: {COLORS['color.text.ink']}; padding-top: {SIZES['space.1']}px;")
        self.choice.setFixedHeight(RULE)
        super().__init__([(self.choice, 3), (ruled(last_day_text(goal), "paperMuted"), 2)], below=MEDIUM)

    def adapt(self, width: int) -> None:
        super().adapt(width)
        stacked = width < self._below
        self._box.setSpacing(0 if stacked else SIZES["space.6"])
        said = fill(self._name, _NARROW_GOAL) if stacked else self._name  # A radio button does not wrap.
        self.choice.setText(said)
        self.choice.setFixedHeight(RULE * (said.count("\n") + 1))


class GoalCard(RuledCard):
    """The goal that the pilot has set himself, or those that he can set. Without ``act`` it only tells."""

    def __init__(self, goals: PilotGoals, act: GoalActs | None) -> None:
        offered = goals.possible if act is not None else ()
        super().__init__(WHAT_TO_DO if goals.current is None and offered else SET_HIMSELF)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # A one-time target after a press.
        self.choices: dict[str, QRadioButton] = {}
        self.failure: RuledText | None = None
        if goals.current is not None:
            self._tell(goals.current)
        elif goals.closed:
            self.add(ruled(GOALS[goals.closed], "paperStrong"))
            self.add(ruled(GOAL_CLOSED))
            if offered:
                self.blank()
        if act is not None and goals.current is not None:
            self._leave(goals.current, act)
        elif act is not None and offered:
            self._offer(offered, act)
        self.blank()
        self.footnote()

    def _tell(self, told: OpenGoal) -> None:
        self.add(ruled(GOALS[told.goal.name], "paperStrong"))
        self.add(ruled(last_day_text(told.goal), "paperMuted"))
        if told.goal.men:
            self.add(ruled(men_text(told.goal)))
        for line in progress_lines(told):
            self.add(ruled(line))

    def _leave(self, told: OpenGoal, act: GoalActs) -> None:
        self._say_failure(act, "Your goal was not given up. Your records were not changed.")
        if not act.leaving and not act.working:
            self.add(_on_line(link("Give it up", act.ask)))
            return
        self.blank()
        self.add(ruled(LEAVE_FREE if told.free else LEAVE_LATER))
        give, keep = QPushButton("Giving it up\u2026" if act.working else "Give it up"), QPushButton("Keep it")
        give.clicked.connect(lambda: act.give_up(told.key))
        keep.clicked.connect(lambda: act.keep())
        for button in (give, keep):
            button.setEnabled(not act.working)
        self.add(_in_row(give, keep))

    def _offer(self, possible: Sequence[StoryGoal], act: GoalActs) -> None:
        group, men = QButtonGroup(self), ruled("")
        button = QPushButton("Setting it\u2026" if act.working else "Set this goal")

        def choose(goal: StoryGoal) -> None:
            act.choose(goal.name)
            button.setEnabled(not act.working)
            men.setText(men_text(goal) if goal.men else "")
            men.setVisible(bool(goal.men))

        for goal in possible:
            row = _GoalRow(goal)
            row.choice.setEnabled(not act.working)
            group.addButton(row.choice)
            self.choices[goal.name] = row.choice
            self.add(row)
        self.add(men)
        men.hide()
        button.setEnabled(False)
        for goal in possible:
            if goal.name == act.chosen:
                self.choices[goal.name].setChecked(True)
                choose(goal)
            self.choices[goal.name].toggled.connect(lambda on, goal=goal: choose(goal) if on else None)
        button.clicked.connect(lambda: act.set_goal(act.chosen))
        self._say_failure(act, "Your goal was not set. Your records were not changed.")
        self.add(_in_row(button))

    def _say_failure(self, act: GoalActs, said: str) -> None:
        if act.failed:
            self.failure = outcome(said)
            self.add(self.failure)


# ── Squadron ──


class SquadronCard(RuledCard):
    """How the squadron is as a whole, and why."""

    def __init__(self, squadron: SquadronSpirits) -> None:
        said = squadron_sentence(squadron.spirits.band)
        super().__init__(said)
        for line in _sentences([condition_sentence(cause) for cause in squadron.spirits.causes]):
            self.add(line)
        self.blank()
        self.footnote()


class PeopleCard(RuledCard):
    """People who are in no list or count of the game, with what they think of the pilot."""

    def __init__(self, title: str, people: Sequence[CompanionStory], about: Callable[[CompanionStory], str],
                 open_page: Callable[[str], None], note: str = "") -> None:
        super().__init__(title)
        if note:
            self.add(ruled(note, "paperMuted"))
            self.blank()
        self.names: dict[str, QPushButton] = {}
        for companion in people:
            person, said = companion.person, about(companion)
            name = NameButton(companion.name, ", ".join(filter(None, (f"Page of {companion.name}", said))),
                              lambda person=person: open_page(person))
            self.names[person] = name
            toward = ruled(companion.regard.band if companion.regard is not None else "")
            toward.setAccessibleName(f"Toward you: {toward.text()}")
            self.add(RuledColumns([(_stack(_on_line(name), ruled(said, "paperMuted") if said else None), 3),
                                   (_stack(toward), 2)], below=0))
        self.blank()
        self.footnote()


class GroundCrewCard(PeopleCard):
    """The two people whom WoFF Mate created."""

    def __init__(self, crew: Sequence[CompanionStory], open_page: Callable[[str], None]) -> None:
        super().__init__("Ground crew", crew, role_text, open_page)


class FlightCard(PeopleCard):
    """The men whom the game names in the formations of the pilot, and nowhere else."""

    def __init__(self, men: Sequence[CompanionStory], open_page: Callable[[str], None]) -> None:
        super().__init__("Men who fly with you", men, lambda man: ABSENT if man.absent else "", open_page,
                         FROM_FLIGHTS)


class _Record(PaperCard):
    """What the game keeps of a companion; a medal without a picture in the game is only named."""

    def __init__(self, name: str, member: CareerMember | None, back: QWidget, image: ImageHook,
                 medals: Mapping[str, bytes]) -> None:
        super().__init__()
        inside = QVBoxLayout(self)
        pad(inside)
        inside.setSpacing(SIZES["space.2"])
        inside.addWidget(back)
        rank = rank_card(member.insignia, member.rank_and_role, image) if member is not None else None
        about: list[QWidget] = [text(name, "paperDisplay")]
        if rank is None:
            about.append(Field("Rank", (member.rank_and_role if member is not None else "") or "Not available"))
        if member is not None:
            about.append(Field("Status", member.status or "Not available"))
            if member.missions.value is not None:
                about.append(Field("Missions", str(member.missions.value)))
            born = ", ".join(part for part in (date_text(member.born_on) if member.born_on.value is not None else "",
                                               member.birth_place) if part)
            if born:
                about.append(Field("Born", born))
        column = QWidget()
        lines = QVBoxLayout(column)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(SIZES["space.2"])
        for part in about:
            lines.addWidget(part)
        lines.addStretch(1)
        self._top = beside_rank(column, rank)
        inside.addWidget(self._top)
        if member is None:
            return
        if member.medals:
            inside.addWidget(text("Medals", "paperTitle"))
            for medal in member.medals:
                inside.addWidget(medal_line(medal, medals, image))
        if member.biography:
            inside.addWidget(text("Biography", "paperTitle"))
            inside.addWidget(text(member.biography, "paper"))

    def adapt(self, width: int) -> None:
        if isinstance(self._top, Columns):
            self._top.adapt(width)


class CompanionPage(QWidget):
    """Who one companion is: what the game records of him and, in a story, who he is to the pilot.

    The record of a real one stays on plain paper.
    """

    def __init__(self, companion: CompanionStory | None, member: CareerMember | None, close: Callable[[], None],
                 image: ImageHook, medals: Mapping[str, bytes], items: ItemsCard | None = None,
                 hear: Callable[[], None] | None = None) -> None:
        super().__init__()
        name = companion.name if companion is not None else member.name if member is not None else ""
        self.setAccessibleName(f"Page of {name or _NAMELESS}")
        # A one-time target when the page opens; Tab goes on to the link below.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SIZES["space.6"])
        self._about: _Record | None = None
        self._items, self._sheet = items, RuledCard(f"{name} and you", heading=False)
        sheet, back = self._sheet, link("Back to the squadron", close)
        if companion is not None and (companion.fictional or companion.from_flights):
            sheet.add(_on_line(back))
            sheet.add(ruled(name, "paperHeading"))
            sheet.add(ruled(role_text(companion) if companion.fictional else FROM_FLIGHTS, "paperMuted"))
            if companion.absent:
                sheet.add(ruled(ABSENT, "paperMuted"))
        else:
            self._about = _Record(name or _NAMELESS, member, back, image, medals)
            layout.addWidget(self._about)
            if items is not None:
                layout.addWidget(items)
        if companion is None or companion.regard is None:
            sheet.hide()
            sheet.setParent(self)
            return
        if hear is not None:
            sheet.add(ruled(f"{companion.name} wants a word", "paperTitle"))
            button = QPushButton("Hear him")
            button.setAccessibleName(f"Hear {companion.name}")
            button.clicked.connect(lambda: hear())
            sheet.add(_in_row(button))
        self._tell(sheet, companion, companion.regard)
        layout.addWidget(sheet)

    def adapt(self, width: int) -> None:
        self._sheet.adapt(width)
        if self._about is not None:
            self._about.adapt(width)
        if self._items is not None:
            self._items.adapt(width)

    @staticmethod
    def _tell(sheet: RuledCard, companion: CompanionStory, regard: StoryBand) -> None:
        over = companion.frozen_on is not None
        described = descriptors_text(companion)
        if described:
            sheet.add(ruled(described))
        if companion.mourning:
            sheet.add(ruled(f"He is mourning {companion.mourning}."))
        if described or companion.mourning:
            sheet.blank()
        sheet.add(ruled(f"Toward you, until {day_text(companion.frozen_on)}"
                        if companion.frozen_on is not None else "Toward you", "paperTitle"))
        sheet.add(Scale("Toward you", SCALES["regard"], regard.band))
        if not over:
            sheet.add(ruled(familiarity_text(companion)))
        causes = [said for cause in regard.causes if (said := regard_sentence(cause))]
        if causes:
            sheet.blank()
            sheet.add(ruled(f"Why he {'was' if over else 'is'} {regard.band.lower()}", "paperTitle"))
            for said in causes:
                sheet.add(ruled(said))
        memories = [(lines, memory.band) for memory in companion.memories
                    if (lines := memory_lines(memory)) is not None]
        if memories:
            sheet.blank()
            sheet.add(ruled("What he remembers", "paperTitle"))
            for (said, known), strength in memories:
                sheet.add(RuledColumns([(_stack(ruled(said), ruled(known, "paperMuted")), 3),
                                        (_stack(ruled(strength)), 1)], below=0))
        sheet.blank()
        sheet.footnote()
