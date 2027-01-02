"""One wording for every value: zero, unknown and unavailable stay different."""
from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, timezone
from typing import NamedTuple

from ..ace_medals import AceMedal
from ..career_views import (
    CareerMember,
    CareerStory,
    HistoricalPilot,
    SquadronGap,
    SquadronPeriod,
)
from ..nation import NationServicePresentation
from ..ui_contracts import (
    Completeness,
    FieldValue,
    MissionSummary,
    SnapshotEnvelope,
    UnavailableReason,
)

_UNAVAILABLE = {
    UnavailableReason.UNKNOWN: "Unknown",
    UnavailableReason.REDACTED: "Hidden",
    UnavailableReason.SOURCE_CONFLICT: "Unknown — source conflict",
    UnavailableReason.TRUNCATED: "Not available — incomplete",
    UnavailableReason.UNREADABLE: "Not available — unreadable",
    UnavailableReason.UNSUPPORTED: "Not available — unsupported",
}
_SHORT = {
    UnavailableReason.UNKNOWN: "Unknown",
    UnavailableReason.SOURCE_CONFLICT: "Unknown",
    UnavailableReason.REDACTED: "Hidden",
}
# English on every system; the locale never changes a date.
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LONG_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_SERVICES = {"RFC": "Royal Flying Corps", "RNAS": "Royal Naval Air Service", "RAF": "Royal Air Force"}


def field_text(value: FieldValue) -> str:
    if value.value is not None:
        return str(value.value)
    if value.reason is None:
        raise ValueError("Unavailable value requires a reason")
    return _UNAVAILABLE.get(value.reason, "Not available")


def short_text(value: FieldValue) -> str:
    """One whole word for a narrow table cell; the full wording stays in the tooltip and panel."""
    if value.value is not None:
        return str(value.value)
    if value.reason is None:
        raise ValueError("Unavailable value requires a reason")
    return _SHORT.get(value.reason, "N/A")


def day_text(moment: date) -> str:
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year}"


def long_day_text(moment: date) -> str:
    return f"{moment.day} {_LONG_MONTHS[moment.month - 1]} {moment.year}"


def short_day_text(moment: date) -> str:
    """Without the year, where a heading already states it."""
    return f"{moment.day} {_MONTHS[moment.month - 1]}"


def ended_badly(result: FieldValue[str]) -> bool:
    """Whether the words of the result tell a loss; the color only repeats them."""
    said = (result.value or "").casefold()
    return any(word in said for word in ("crash", "force", "shot", "wounded", "captur", "killed", "died", "missing"))


def month_name(moment: date) -> str:
    return f"{_LONG_MONTHS[moment.month - 1]} {moment.year}"


def short_month_text(moment: date) -> str:
    return f"{_MONTHS[moment.month - 1]} {moment.year}"


def month_text(value: FieldValue[datetime]) -> str:
    return month_name(value.value) if value.value is not None else "Date unknown"


def weekday_text(moment: date) -> str:
    return _WEEKDAYS[moment.weekday()]


def days_text(first: date, last: date) -> str:
    """Both days included: `2 Apr 1917`, `16 to 19 Feb 1916`, `30 Nov to 1 Dec 1916`."""
    if first == last:
        return day_text(first)
    start = day_text(first).split()
    kept = 1 if (first.year, first.month) == (last.year, last.month) else 2 if first.year == last.year else 3
    return f"{' '.join(start[:kept])} to {day_text(last)}"


def date_text(value: FieldValue[datetime]) -> str:
    return day_text(value.value) if value.value is not None else field_text(value)


def time_text(value: FieldValue[datetime]) -> str:
    """The supplied clock time, never converted to local time."""
    return f"{value.value:%H:%M}" if value.value is not None else field_text(value)


def moment_text(value: FieldValue[datetime]) -> str:
    if value.value is None:
        return field_text(value)
    return f"{date_text(value)} at {time_text(value)}"


def minutes_text(minutes: int) -> str:
    return duration_text(FieldValue.known(minutes))


def duration_text(minutes: FieldValue[int]) -> str:
    if minutes.value is None:
        return field_text(minutes)
    hours, rest = divmod(minutes.value, 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def claims_text(mission: MissionSummary) -> str:
    claims, confirmed = mission.claims, mission.confirmed_victories
    if claims.value is None or confirmed.value is None:
        return f"Claims: {field_text(claims)}. Confirmed: {field_text(confirmed)}."
    return f"{claims.value} {'claim' if claims.value == 1 else 'claims'}, {confirmed.value} confirmed."


def mission_text(mission: MissionSummary) -> str:
    """Date, result and claims as short sentences; the result is free text."""
    result = field_text(mission.result).rstrip(".")
    return f"{moment_text(mission.occurred_at)}. {result}. {claims_text(mission)}"


def service_field(affiliation: FieldValue[NationServicePresentation]) -> tuple[str, str]:
    """Caption and value; a nation never stands in for a missing service."""
    value = affiliation.value
    if value is None:
        return "Service", field_text(affiliation)
    if value.service_label:
        name = _SERVICES.get(value.service_label)
        return "Service", f"{name} ({value.service_label})" if name else value.service_label
    if value.nation_state == "unsupported":
        return "Service", _UNAVAILABLE[UnavailableReason.UNSUPPORTED]
    return ("Country", value.nation_label) if value.nation_label else ("Service", "Unknown")


def slot_text(slot: FieldValue[int]) -> str:
    return f"WoFF Pilot {slot.value}" if slot.value is not None else field_text(slot)


def observed_text(envelope: SnapshotEnvelope) -> str:
    moment = envelope.observed_at.value
    if moment is None:
        return "Observation time unknown."
    moment = moment.astimezone(timezone.utc)
    return f"Observed {day_text(moment)}, {moment:%H:%M} UTC."


def coverage_text(envelope: SnapshotEnvelope) -> str:
    complete = envelope.completeness is Completeness.COMPLETE
    return f"{'Complete' if complete else 'Partial'} record. {observed_text(envelope)}"


def excerpt(text: str, limit: int = 280) -> str:
    """The first words of a narrative; blanks around it carry nothing."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if not text[limit].isspace():  # The limit falls inside a word.
        cut = cut.rsplit(None, 1)[0]
    return f"{cut.rstrip()}…"


_SQUADRON_GAPS = {
    SquadronGap.NO_GAME_FOLDER: "Not available. The simulator's CampaignData folder was not found; "
                                "open this window with --game-data and its path.",
    SquadronGap.NO_SQUADRON_OR_DATE: "Not available. This career has no readable squadron and date.",
    SquadronGap.UNREADABLE: "Not available. A squadron file of the simulator could not be read.",
    SquadronGap.NO_PERIOD: "Not available. No squadron file of the simulator covers this squadron and date.",
}


_NOTHING_REPORTED = {"No Material Issues to Report", "No Man Power Issues to Report"}


def _situation(note: str) -> str:
    """The simulator's short note, without its abbreviations."""
    if note in _NOTHING_REPORTED:
        return "No problems reported"
    note = re.sub(r"\bac\b", "aircraft", note)
    return re.sub(r"^(HS|Hisso)\b", "Hispano-Suiza", note) or "Not available"


def squadron_history_card(period: SquadronPeriod | SquadronGap) -> tuple[str, list[str]]:
    """Title and lines of the card for the simulator's own squadron record."""
    if isinstance(period, SquadronGap):
        return "Squadron history", [_SQUADRON_GAPS[period]]
    days = day_text(period.starts_on)
    if period.ends_on != period.starts_on:
        days += f" to {day_text(period.ends_on)}"
    unknown = "Not available"
    base = period.base or unknown
    return f"Squadron history, {days}", [
        period.name or unknown,
        f"Base: {base}, {period.sector}" if period.sector else f"Base: {base}",
        f"Aircraft types: {', '.join(period.aircraft) or unknown}",
        f"Role: {period.role or unknown} · Quality: {period.quality or unknown}",
        f"Aircraft and equipment situation: {_situation(period.supplies)}",
        f"Personnel situation: {_situation(period.personnel)}",
    ]


class RosterRow(NamedTuple):
    name: str
    rank: str
    victories: str
    about: str
    pilot_id: str | None = None  # Only a historical pilot has a profile to open.
    companion_id: str | None = None  # Only a companion of the squadron story has a page.
    toward: str = ""  # What he thinks of the pilot, in the squadron story.
    group: str = "In your career"
    lines: tuple[str, ...] = ()  # What his card says below the rank.
    own: bool = False
    photo: bytes | None = None
    medals: tuple[str, ...] = ()
    insignia: str = ""  # Of his rank: the name of its drawing.


_SERVING = {"active", "in service"}  # What a card leaves out, since it is the rule.


def _count_text(count: int | None, one: str, many: str) -> str:
    """`No victories`, `1 victory`, `2 victories`; empty without a number."""
    return "" if count is None else f"{count or 'No'} {one if count == 1 else many}"


def _career_row(member: CareerMember, story: CareerStory | None) -> RosterRow:
    about = ["Your pilot" if member.is_own_pilot else "Companion in your career",
             member.status or "Status not available"]
    missions = member.missions.value
    if missions is not None:
        about.append(f"{missions} {'mission' if missions == 1 else 'missions'}")
    if member.born_on.value is not None:
        about.append(f"Born {date_text(member.born_on)}")
    if member.medals:
        about.append(f"{'Medal' if len(member.medals) == 1 else 'Medals'}: {', '.join(member.medals)}")
    if member.biography:
        about.append(member.biography.rstrip("."))
    told = next((companion for companion in story.companions if companion.person == member.member_id),
                None) if story is not None and member.member_id else None
    toward = told.regard.band if told is not None and told.regard is not None and not told.dead else ""
    lines = []
    if member.is_own_pilot:
        lines.append(_count_text(member.confirmed_victories.value, "victory", "victories")
                     or f"Victories: {field_text(member.confirmed_victories)}")
    else:
        lines.append(_count_text(missions, "mission", "missions"))
        if member.confirmed_victories.value:
            lines.append(_count_text(member.confirmed_victories.value, "victory", "victories"))
    if (member.status or "").casefold() not in _SERVING:
        lines.append(member.status)
    if toward:
        lines.append(f"Toward you: {toward}")
    return RosterRow(member.name or "Name not available", member.rank_and_role or "Rank not available",
                     field_text(member.confirmed_victories), ". ".join(about) + ".",
                     companion_id=member.member_id or None, toward=toward,
                     group="Observers" if member.observer else "In your career",
                     lines=tuple(line for line in lines if line), own=member.is_own_pilot,
                     medals=member.medals, insignia=member.insignia)


def victories_text(pilot: HistoricalPilot) -> str:
    return str(pilot.victories) if pilot.victories is not None else "Not available"


def worn_medals(pilot: HistoricalPilot) -> tuple[str, ...]:
    """The names for the portrait, where a medal with a bar stands for the medal and its earlier bars."""
    names = [medal.name for medal in pilot.medals]
    barred = {name: name.partition(" with the ")[0] for name in names}
    last = {medal: name for name, medal in barred.items()}  # Oldest first, so the last one stays.
    return tuple(name for name in names if last[barred[name]] == name)


def medal_day_text(medal: AceMedal) -> str:
    return day_text(medal.day) if medal.whole_day else day_text(medal.day).partition(" ")[2]


def _historical_row(pilot: HistoricalPilot) -> RosterRow:
    medals = worn_medals(pilot)
    said = f" {'Medal' if len(medals) == 1 else 'Medals'}: {', '.join(medals)}." if medals else ""
    return RosterRow(pilot.name, pilot.rank or "Rank not available", victories_text(pilot),
                     f"Historical pilot.{said}", pilot.identifier, group="Historical pilots of the squadron",
                     lines=(_count_text(pilot.victories, "victory", "victories")
                            or "Victories: Not available",), photo=pilot.photo, medals=medals, insignia=pilot.insignia)


def squadron_roster(members: Sequence[CareerMember] | None, period: SquadronPeriod | SquadronGap,
                    story: CareerStory | None = None) -> tuple[list[RosterRow], list[str]]:
    """Everyone known in the squadron, and what the list cannot say.

    The career comes first, then the historical pilots, and the observers after every pilot.
    """
    rows = [_career_row(member, story) for member in members or () if not member.observer]
    notes = []
    if members is None:
        notes.append("The members of this career could not be read.")
    if isinstance(period, SquadronPeriod):
        rows += [_historical_row(pilot) for pilot in period.pilots]
        if period.unnamed_pilots:
            noun = "pilot" if period.unnamed_pilots == 1 else "pilots"
            notes.append(f"{period.unnamed_pilots} more listed {noun} could not be named.")
        if period.pilots:
            notes.append("Select the name of a historical pilot to read the profile.")
    rows += [_career_row(member, story) for member in members or () if member.observer]
    return rows, notes
