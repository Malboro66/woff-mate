"""What a state notice says and offers; the contract supplies every state and message."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from ..ui_contracts import ScreenState, SnapshotEnvelope, SnapshotReason, WarningCode
from .formatting import observed_text

VIEWS = {
    "OPR-01": "operations overview", "DOS-01": "pilot dossier", "MIS-01": "mission log",
    "SQD-01": "squadron roster", "JRN-01": "war diary", "RPT-01": "report library",
    "SYS-01": "data status",
}
EMPTY_MESSAGES = {
    "OPR-01": "No operations recorded in this synthetic view.",
    "DOS-01": "No pilot dossier entries recorded in this synthetic view.",
    "MIS-01": "No missions recorded in this synthetic view.",
    "SQD-01": "No squadron members recorded in this synthetic view.",
    "JRN-01": "No diary entries recorded in this synthetic view.",
    "RPT-01": "No reports recorded in this synthetic view.",
    "SYS-01": "No diagnostics recorded in this synthetic view.",
}


class Tone(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class Action(Enum):
    RETRY = "Retry view"
    STATUS = "View data status"
    CAREER = "Select career"


@dataclass(frozen=True)
class Notice:
    tone: Tone
    icon: str
    title: str
    lines: tuple[str, ...]
    actions: tuple[Action, ...] = ()

    @property
    def spoken(self) -> str:
        title = self.title if self.title.endswith(".") else f"{self.title}."
        return " ".join((title, *self.lines))


# Ready views: the first code present names the condition, every message is listed.
_READY = (
    (WarningCode.SOURCE_CONFLICT, Tone.WARNING, "partial", "Sources disagree", True),
    (WarningCode.PARTIAL_RECORD, Tone.WARNING, "partial", "Partial record", True),
    (WarningCode.REDACTED_FIELDS, Tone.INFO, "information", "Some details are hidden", False),
    (WarningCode.FRESHNESS_UNKNOWN, Tone.WARNING, "stale", "Age of this record unknown", False),
)
# Rejected or aged sources: tone, icon and title; {View} starts a sentence.
_SOURCES = {
    SnapshotReason.SOURCE_UNAVAILABLE: (Tone.WARNING, "stale", "{View} not available"),
    SnapshotReason.SOURCE_TRUNCATED: (Tone.WARNING, "partial", "{View} incomplete"),
    SnapshotReason.SOURCE_UNSUPPORTED: (Tone.WARNING, "information", "{View} format not supported"),
    SnapshotReason.SOURCE_UNREADABLE: (Tone.ERROR, "error", "{View} could not be read"),
    SnapshotReason.SNAPSHOT_EXPIRED: (Tone.WARNING, "stale", "This is an older record"),
}
_SYNTHETIC_VIEW = " in this synthetic view"
_UNCHANGED = "Your records were not changed."


def notice_for(screen: str, envelope: SnapshotEnvelope, retained: bool = False,
               synthetic: bool = True) -> Optional[Notice]:
    """Return the page notice, or None when a ready view has nothing to report.

    A stored career leaves out how the data was read. An unknown value says so in its
    place, and the page itself tells of missions that it cannot list.
    """
    view = VIEWS[screen]
    state, reason = envelope.state, envelope.reason
    messages = [warning.message for warning in envelope.warnings]
    if envelope.failure is not None:
        messages.append(envelope.failure.message)
    # SYS-01 is the data status, so it never links to itself.
    status = () if screen == "SYS-01" else (Action.STATUS,)

    def build(tone: Tone, icon: str, title: str, extra: tuple[str, ...] = (),
              actions: tuple[Action, ...] = ()) -> Notice:
        title = title.format(view=view, View=view[0].upper() + view[1:])
        return Notice(tone, icon, title, tuple(dict.fromkeys((*messages, *extra))), actions)

    if state is ScreenState.READY:
        if not envelope.warnings:
            return None
        codes = {warning.code for warning in envelope.warnings}
        if not synthetic and codes == {WarningCode.PARTIAL_RECORD}:
            return None
        for code, tone, icon, title, linked in _READY:
            if code in codes:
                return build(tone, icon, title, actions=status if linked else ())
        return build(Tone.WARNING, "partial", "Partial record", actions=status)
    if state is ScreenState.LOADING:
        return build(Tone.INFO, "information", "Loading {view}.")
    if state is ScreenState.EMPTY:
        empty = EMPTY_MESSAGES[screen]
        if screen == "SQD-01" and not synthetic:
            # The list below still holds the career's own pilot and the historical ones.
            return build(Tone.INFO, "information", "No companions recorded.")
        if not synthetic:
            return build(Tone.INFO, "information", empty.replace(_SYNTHETIC_VIEW, ""))
        return build(Tone.INFO, "information", empty, ("The source was read and returned no records.",))
    if state is ScreenState.MISSING:
        if reason is SnapshotReason.CAREER_NOT_SELECTED:
            return build(Tone.INFO, "information", "Select a career",
                         ("Choose a career above to open this view.",), (Action.CAREER,))
        if not synthetic and screen == "RPT-01":
            return build(Tone.INFO, "information", "No reports yet.")
        owner = "view has no source" if screen == "SYS-01" else "career has no source for this view"
        owner = f"synthetic {owner}" if synthetic else owner
        return build(Tone.WARNING, "information", "No source for {view}", (f"This {owner}.",), status)
    if state is ScreenState.STALE_OR_UNAVAILABLE and reason is not None:
        tone, icon, title = _SOURCES[reason]
        extra: tuple[str, ...] = ()
        if reason is SnapshotReason.SOURCE_UNAVAILABLE:
            extra = ("No current value is inferred.", *((observed_text(envelope),) if retained else ()))
        elif reason is SnapshotReason.SNAPSHOT_EXPIRED:
            extra = (observed_text(envelope),)
        retry = (Action.RETRY,) if screen == "OPR-01" else ()
        return build(tone, icon, title, extra, (*retry, *status))
    if reason is SnapshotReason.REQUEST_CANCELLED:
        return build(Tone.INFO, "information", "Loading was cancelled", actions=status)
    title = ("The {view} took too long to load" if reason is SnapshotReason.REQUEST_TIMEOUT
             else "The {view} could not be loaded")
    return build(Tone.ERROR, "error", title, (_UNCHANGED,), (Action.RETRY, *status))


def mission_not_found(state: Optional[Notice] = None) -> Notice:
    """The overview offered a mission whose ID the log on screen does not hold.

    One notice per page: what the log itself reports follows in the same notice.
    """
    also = (f"{state.title}.", *state.lines) if state is not None else ()
    return Notice(Tone.WARNING, "information", "Mission not found in the log",
                  ("The overview lists it, but this log does not.", *also), (Action.STATUS,))
