"""The generated diary is written in English, like the game data it quotes."""

import re

import pytest

from ..narrative_generator import NarrativeGenerator

PORTUGUESE = re.compile(
    r"[À-ÿ]|\b(hoje|numa?|meu|minha|esquadrilha|avi|uma?|para|como|com|foi|fui|de|do|da)\b",
    re.I,
)


def _narrate(**mission) -> str:
    base = {"date": "1917-04-06", "missionType": "Offensive Patrol (OP)",
            "aircraft": "Sopwith_Camel", "result": "Completed"}
    return NarrativeGenerator().generate("Fictional Aviator", {**base, **mission})


MISSIONS = [
    {}, {"weather": "Cloudy"}, {"weather": "Clear"}, {"weather": "Rain"},
    {"enemyContacts": 3}, {"enemyContacts": 3, "claimsCount": 1},
    {"enemyContacts": 3, "victories": [{"enemyType": "Albatros D.III"}]},
    {"victories": [{"enemyType": "Albatros D.III"}, {"enemyType": ""}]},
    {"victories": [{"enemyType": ""}, {"enemyType": ""}]},
    {"enemyContacts": 3, "claimsCount": 2}, {"woundsReceived": 1},
    {"result": "Shot Down"}, {"result": "Force-Landed (Enemy Lines)"},
    {"damageReceived": 1}, {"result": "Died in Line of Duty"},
    {"result": "Shot Down — Died in Line of Duty"},
]


@pytest.mark.parametrize("mission", MISSIONS)
def test_mission_entry_has_no_portuguese(mission: dict) -> None:
    assert not PORTUGUESE.search(_narrate(**mission))


@pytest.mark.parametrize(("new", "old"), [
    ("Wounded", "Active"), ("Leave", "Active"), ("Active", "Wounded"),
    ("Active", "Leave"), ("Active", None),
])
def test_life_event_has_no_portuguese(new, old) -> None:
    text = NarrativeGenerator().generate_life_event(new, old, "Captain", "Lieutenant")
    assert text and not PORTUGUESE.search(text)


@pytest.mark.parametrize("event", ["wounded", "kia", "missing", "new"])
def test_wingman_event_has_no_portuguese(event: str) -> None:
    text = NarrativeGenerator().generate_wingman_event("Robert Baker", event)
    assert text and "Robert Baker" in text and not PORTUGUESE.search(text)


def test_game_terms_are_quoted_as_the_game_writes_them() -> None:
    assert "Today's mission: Offensive Patrol (OP), in my Sopwith Camel." in _narrate()


def test_absent_mission_details_have_english_defaults() -> None:
    text = NarrativeGenerator().generate("Fictional Aviator", {})
    assert text.startswith("Unknown date\nToday's mission: patrol, in my unknown aircraft.")


@pytest.mark.parametrize(("contacts", "expected"), [
    (1, "We met 1 enemy aircraft."), (3, "We met 3 enemy aircraft."),
])
def test_enemy_contacts_are_counted(contacts: int, expected: str) -> None:
    assert expected in _narrate(enemyContacts=contacts)
