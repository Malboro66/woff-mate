"""The fixed sentences of the squadron story, from docs/ui/rpg-story-screens.md. None is generated."""
from __future__ import annotations

import logging
from collections.abc import Mapping

from ..career_views import (
    CompanionStory,
    HeldTrait,
    OpenGoal,
    StoryCause,
    StoryChange,
    StoryEncounter,
    StoryGoal,
    StoryMemory,
    StorySubject,
)
from ..rpg_condition import BANDS
from ..rpg_social import REGARD_BANDS
from .formatting import day_text

log = logging.getLogger("WoFFWatch")
FOOTNOTE = "Part of the WoFF Mate story, not a game record."
TOWARD_NOTE = "Toward you is part of the WoFF Mate story, not a game record."
FROM_FLIGHTS = "Known to WoFF Mate by name, from your flights"
ABSENT = "You have not flown together lately."
UNREADABLE = "The squadron story could not be read. Your records were not changed."
NO_DATE = "The squadron story can begin after WoFF Mate reads a campaign date for this pilot."
# The words of each scale, in their fixed order.
SCALES: Mapping[str, tuple[str, ...]] = {
    **{state: tuple(word for _, word in bands) for state, bands in BANDS.items()},
    "regard": tuple(word for _, word in REGARD_BANDS),
}
_ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth")
_COUNTS = {4: "four", 5: "five"}
_ROLES = {"mechanic": "Your mechanic, created by WoFF Mate",
          "adjutant": "Squadron adjutant, created by WoFF Mate",
          "observer": "Observer in your squadron"}
_FAMILIARITY = {
    "Barely known": "You barely know each other.",
    "Acquainted": "You know each other.",
    "Well known": "You know each other well.",
}

_CONDITION = {
    "dangerous task": "You flew a dangerous task on {date}.",
    "shot down": "You were shot down on {date}.",
    "crash landing": "You crashed on landing on {date}.",
    "forced landing": "You were forced to land on {date}.",
    "aircraft damaged": "Your aircraft was damaged on {date}.",
    "certain enemy contact": "You met the enemy on {date}.",
    "probable enemy contact": "You probably met the enemy on {date}.",
    "machine not returned": "Probably not every machine of your formation came back on {date}.",
    "claim submitted": "You claimed a victory on {date}.",
    "claim confirmed": "Your victory had been confirmed by {date}.",
    "claim rejected": "Your claim had been rejected by {date}.",
    "companion killed": "{name} had been killed by {date}.",
    "companion missing": "{name} was missing by {date}.",
    "companion captured": "{name} had been captured by {date}.",
    "companion wounded": "{name} had been wounded by {date}.",
    "formation victory": "Your formation reported a victory on {date}.",
    "missing man alive": "You knew by {date} that {name} was alive.",
    "wounded": "You had been wounded by {date}.",
    "minor injury": "You were bruised on {date}.",
    "a good night's rest": "You slept well after {date}.",
    "a sleepless night": "You slept badly after {date}.",
    "good news or good company": "Good news after {date}.",
    "bad news": "Bad news after {date}.",
    "the danger comes back to mind": "{date} came back to you.",
    "encounter": "You talked with {name} on {date}.",
    # Drafts of docs/architecture/rpg-personal-goals.md, like the texts of the goals below.
    "goal met": "You met your goal on {date}.",
    "goal met, within reach": "You met your goal on {date}.",
    "goal met, demanding": "You met your goal on {date}.",
    "goal missed, within reach": "You missed your goal on {date}.",
    "goal missed, demanding": "You missed your goal on {date}.",
    "goal given up, within reach": "You gave up your goal on {date}.",
    "goal given up, demanding": "You gave up your goal on {date}.",
    "recovery": "This changed with time.",
}
_REGARD = {
    "pilot shot down": "You were shot down and survived.",
    "claim confirmed": "Your victory was confirmed.",
    "claim rejected": "Your claim was rejected.",
    "companion killed": "You both lost {name}.",
    "pilot wounded": "You were wounded.",
    "promotion": "You were promoted.",
    "encounter": "You talked on {date}.",
    "overheard": "He heard what you said on {date}.",
    "recovery": "This changed with time.",
}
_MEMORIES = {
    "pilot shot down": "The day you were shot down",
    "claim confirmed": "Your confirmed victory",
    "companion killed": "The death of {name}",
    "pilot wounded": "Your wound",
    "companion wounded": "The wound of {name}",
    "own wound": "His own wound",
    "own promotion": "His promotion",
    "encounter": "Your talk",
    "overheard": "What you said to the mechanic",
}
_DATED = frozenset({"pilot shot down", "encounter", "overheard"})
_TRAITS = {
    "Veteran": "You flew your fiftieth mission of this story on {date}.",
    "Ace": "By {date}, five victories of this story had been confirmed.",
    "Survivor": "By {date}, you had survived five hard landings in this story.",
    "Hardened": "By {date}, dangerous tasks made up at least half of your last ten flights with a known task.",
    "Braggart": "By {date}, most of your last five decided claims had been rejected.",
    "Good Comrade": "By {date}, you had stood by people in most of your last ten talks.",
    "Aloof": "By {date}, you had turned people away in most of your last ten talks.",
}
WEIGHT: Mapping[str, str] = {
    "weighs": "The spirits of the squadron weigh on you.",
    "lifts": "The spirits of the squadron lift you.",
}
GOALS: Mapping[str, str] = {
    "one victory": "One confirmed victory",
    "three victories": "Three confirmed victories",
    "five victories": "Five confirmed victories",
    "a medal": "A medal",
    "a promotion": "A promotion",
    "no companion lost, 15 days": "No companion lost for 15 days",
    "no companion lost, 30 days": "No companion lost for 30 days",
    "his own machine home": "Home in your own machine, ten flying days in a row",
    "the whole formation home": "Every machine home, ten flying days in a row",
}
GOAL_ENDS: Mapping[str, str] = {
    "met": "You did what you set out to do.",
    "missed": "You did not do what you set out to do.",
}
WHAT_TO_DO = "What do you want to do?"
SET_HIMSELF = "What you have set yourself"
GOAL_OVERDUE = "The last day has passed. The records are not complete yet."
GOAL_CLOSED = "This goal was closed. It does not count against you."
LEAVE_FREE = "You have only just chosen it. You may choose again."
LEAVE_LATER = "This will weigh on you as if you had missed it."
_NUMBERS = ("None", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten")
_TITLES = {
    StorySubject.FATIGUE: ("You are {now}", "Before, you were {before}."),
    StorySubject.MORALE: ("Your spirits are {now}", "Before, they were {before}."),
    StorySubject.STRESS: ("Your nerves are {now}", "Before, you were {before}."),
    StorySubject.REGARD: ("{name} is {now} now", "Before, he was {before} toward you."),
    StorySubject.SQUADRON: ("The squadron is {now}", "Before, it was {before}."),
}


def _filled(sentences: Mapping[str, str], kind: str, cause_date: str, name: str) -> str | None:
    """The sentence of one kind. A kind without a sentence is a defect: it is logged and left out."""
    sentence = sentences.get(kind)
    if sentence is None:
        log.error("the squadron story has no sentence for: %s", kind)
        return None
    if ("{date}" in sentence and not cause_date) or ("{name}" in sentence and not name):
        log.error("the squadron story lacks a part of the sentence for: %s", kind)
        return None
    return sentence.format(date=cause_date, name=name)


def condition_sentence(cause: StoryCause) -> str | None:
    day = day_text(cause.on) if cause.on is not None else ""
    if cause.kind == "flights" and day:
        return f"You flew on {day}." if cause.count == 1 else f"{cause.count} flights since {day}."
    # His origin goes with the name wherever it appears.
    origin = _ROLES.get(cause.role, "")
    name = f"{cause.person} ({origin[0].lower()}{origin[1:]})" if origin else cause.person
    return _filled(_CONDITION, cause.kind, day, name)


def squadron_sentence(word: str) -> str:
    return f"The squadron is {word.lower()}."


def last_day_text(goal: StoryGoal) -> str:
    return f"Last day: {day_text(goal.last_day)}"


def men_text(goal: StoryGoal) -> str:
    """The companions who count for a goal."""
    *others, last = goal.men
    return f"These men count: {' and '.join(filter(None, (', '.join(others), last)))}."


def progress_lines(told: OpenGoal) -> list[str]:
    """How far the pilot is, in words. Nothing is known between two Dossiers of a medal or a promotion."""
    lines = []
    if told.kind == "victories":
        lines.append(f"{_NUMBERS[told.count]} so far.")
    elif told.kind in {"own machine", "formation"}:
        lines.append("None so far." if not told.count else "One flying day so far." if told.count == 1 else
                     f"{_NUMBERS[told.count]} flying days in a row.")
    elif told.kind == "companions":
        lines.append("Nobody lost so far.")
    if told.waiting == 1:
        lines.append("One claim is still waiting.")
    elif told.waiting:
        many = _NUMBERS[told.waiting] if told.waiting < len(_NUMBERS) else "More than ten"
        lines.append(f"{many} claims are still waiting.")
    return [*lines, GOAL_OVERDUE] if told.overdue else lines


def regard_sentence(cause: StoryCause) -> str | None:
    if cause.kind == "trait":
        if not cause.held:
            return f"Your past reputation still weighs: {cause.trait}."
        return (f"Your reputation counts {'with him' if cause.raised else 'against you'}: {cause.trait}.")
    return _filled(_REGARD, cause.kind, day_text(cause.on) if cause.on is not None else "", cause.person)


def trait_sentence(trait: HeldTrait) -> str | None:
    return _filled(_TRAITS, trait.trait, day_text(trait.gained_on), "")


def memory_lines(memory: StoryMemory) -> tuple[str, str] | None:
    """What he remembers, and its date: only a flight and a talk have a certain one."""
    said = _filled(_MEMORIES, memory.kind, "", memory.person)
    day = day_text(memory.on)
    return None if said is None else (said, day if memory.kind in _DATED else f"known by {day}")


def change_lines(change: StoryChange, name: str) -> tuple[str, str]:
    """Title and explanation of one change since the last flight."""
    if change.subject is StorySubject.TRAIT:
        if not change.now:
            return f"Reputation lost: {change.before}", ""
        day = change.cause.on if change.cause is not None else None
        said = trait_sentence(HeldTrait(change.owner, change.now, day)) if day is not None else None
        return f"New reputation: {change.now}", said or ""
    if change.subject is StorySubject.GOAL:
        return GOAL_ENDS[change.now], f"{GOALS[change.before]}."
    title, before = _TITLES[change.subject]
    sentence = regard_sentence if change.subject is StorySubject.REGARD else condition_sentence
    said = sentence(change.cause) if change.cause is not None else None
    return (title.format(now=change.now.lower(), name=name),
            " ".join(part for part in (said, before.format(before=change.before.lower())) if part))


def scale_name(caption: str, words: tuple[str, ...], current: str) -> str:
    """The whole scale as one phrase, so the other words are never read as the current state."""
    place = _ORDINALS[words.index(current)]
    return f"{caption}: {current}. {place} of {_COUNTS[len(words)]}, from {words[0]} to {words[-1]}."


def role_text(person: CompanionStory | StoryEncounter) -> str:
    return _ROLES[person.role]


def descriptors_text(companion: CompanionStory) -> str:
    words = [word if index == 0 else word.lower() for index, word in enumerate(companion.descriptors)]
    return f"{' and '.join(words)}." if words else ""


def familiarity_text(companion: CompanionStory) -> str:
    return _FAMILIARITY[companion.familiarity]
