"""One wording for every value: zero, unknown and unavailable stay different."""
from __future__ import annotations

from datetime import datetime, timezone

from ..nation import NationServicePresentation
from ..ui_contracts import (
    Completeness, FieldValue, MissionSummary, SnapshotEnvelope, UnavailableReason,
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


def _date(moment: datetime) -> str:
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year}"


def date_text(value: FieldValue[datetime]) -> str:
    return _date(value.value) if value.value is not None else field_text(value)


def time_text(value: FieldValue[datetime]) -> str:
    """The supplied clock time, never converted to local time."""
    return f"{value.value:%H:%M}" if value.value is not None else field_text(value)


def moment_text(value: FieldValue[datetime]) -> str:
    if value.value is None:
        return field_text(value)
    return f"{date_text(value)} at {time_text(value)}"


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


def service_text(affiliation: FieldValue[NationServicePresentation]) -> str:
    """A nation never stands in for a missing service."""
    value = affiliation.value
    if value is None:
        return field_text(affiliation)
    if value.service_label:
        name = _SERVICES.get(value.service_label)
        return f"{name} ({value.service_label})" if name else value.service_label
    if value.nation_state == "unsupported":
        return _UNAVAILABLE[UnavailableReason.UNSUPPORTED]
    return f"{value.nation_label}, service unknown" if value.nation_label else "Unknown"


def slot_text(slot: FieldValue[int]) -> str:
    return f"WoFF Pilot {slot.value}" if slot.value is not None else field_text(slot)


def observed_text(envelope: SnapshotEnvelope) -> str:
    moment = envelope.observed_at.value
    if moment is None:
        return "Observation time unknown."
    moment = moment.astimezone(timezone.utc)
    return f"Observed {_date(moment)}, {moment:%H:%M} UTC."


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
