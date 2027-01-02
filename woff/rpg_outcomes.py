"""What a stored fact means for the life and the career of somebody, for every rule of the RPG."""
from __future__ import annotations

from collections.abc import Iterable

from .rpg_events import Event

DANGEROUS_TASKS = frozenset({
    "Balloon Busting", "Ground Attack / Strafing", "Close Air Support (CAS)",
})
QUIET_TASKS = frozenset({"Test Flight", "Free Flight"})
CAREER_ENDED = frozenset({"killed", "prisoner", "retired"})


def landing_of(result: str) -> str:
    """The kind of hard landing that a stored result states, if any."""
    words = result.casefold()
    if words.startswith("shot down"):
        return "shot down"
    if words.startswith("crash"):
        return "crash landing"
    if words.startswith(("force-landed", "forced landing")):
        return "forced landing"
    return ""


def died(event: Event) -> bool:
    """Whether the result of a mission states the death of the pilot."""
    words = event.facts["result"].casefold()
    return "died" in words or "kia" in words


def fatal_missions(pilot: str, events: Iterable[Event]) -> frozenset[str]:
    """The keys of the missions that killed the pilot, or that may have killed him.

    When only a Dossier states his death, any mission of that date may be the one.
    """
    events = list(events)
    fatal = {
        event.event_key: event.effective_at
        for event in events if event.event_type == "mission_flown" and died(event)
    }
    unexplained = {
        event.effective_at for event in events
        if event.event_type == "status_changed" and event.aggregate_id == pilot
        and event.facts["after"] == "killed"
    } - set(fatal.values())
    return frozenset(fatal) | {
        event.event_key for event in events
        if event.event_type == "mission_flown" and event.effective_at in unexplained
    }
