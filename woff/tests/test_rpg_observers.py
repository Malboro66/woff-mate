"""The observers of the Dossier in the social RPG. Data is invented."""
from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from woff.database import DatabaseManager
from woff.rpg_companions import companions, familiarity
from woff.rpg_encounters import CLOSED, IN_A_FIGHT, OPEN, SHORT_TABLE, offers
from woff.rpg_events import CompanionRecord, FlightRecord, current_events
from woff.rpg_observers import flies_two_seaters, is_two_seater
from woff.version import SCHEMA_VERSION

from .rpg_career import PILOT, companion, day, dossier, mission
from .test_rpg_encounters import DOWN, Talks


def observer(person: str = "O", status: str = "In Service", **values) -> CompanionRecord:
    return companion(person, status, observer=True, **values)


def kinds(talks: Talks) -> dict[str, tuple[str, str]]:
    return {
        person: (known.kind, known.created_at) for person, known in companions(talks.ledger).items()
        if known.kind != "ground crew"
    }


def fly(talks: Talks, number: int, aircraft: str = "F.E.2b", **values) -> None:
    talks.log(mission(number, aircraft=aircraft, **values))


@pytest.mark.parametrize(("aircraft", "expected"), [
    ("F.E.2b", True), ("FE2b", True), ("RAF_BE2c", True), ("B.E.2c", True), ("Re", True), ("R.E.8", True),
    ("Morane Saulnier 'L'", True), ("Sopwith Strutter", True), ("hannover", True),
    ("B.E.2c (HD)", False), ("RAF_BE2c_HD", False), ("Sopwith Strutter B1", False),
    ("Morane Saulnier 'N'", False), ("Airco DH.2", False), ("Nieuport 11", False), ("", False),
])
def test_the_two_seaters_of_the_game(aircraft, expected):
    assert is_two_seater(aircraft) is expected


def test_the_last_mission_says_what_the_squadron_flies():
    flown = [(day(1), "10:00", "nieuport 11"), (day(5), "09:00", "nieuport 11"), (day(5), "15:00", "f.e.2b")]
    assert [flies_two_seaters(flown, day(number)) for number in (0, 4, 5, 9)] == [False, False, True, True]


def test_a_mission_without_an_aircraft_says_nothing():
    assert flies_two_seaters([(day(1), "10:00", "f.e.2b"), (day(2), "10:00", "")], day(3))


def test_an_observer_waits_until_the_squadron_flies_two_seaters():
    talks = Talks()
    talks.dossiers(dossier(0, companion("A"), observer()))
    fly(talks, 1, "Nieuport 11")
    assert kinds(talks) == {"A": ("companion", day(0))}
    assert not [event for event in talks.ledger if event.aggregate_id == "O"]
    fly(talks, 6)
    assert kinds(talks) == {"A": ("companion", day(0)), "O": ("observer", day(6))}
    assert talks.changes("O") == [(day(6), "unknown", "in service")]
    created = next(event for event in talks.current("character_created") if event.aggregate_id == "O")
    assert created.facts["known_at_activation"] is False


def test_a_squadron_of_two_seaters_has_its_observers_from_the_beginning():
    talks = Talks()
    talks.evidence.read_log([mission(-3, aircraft="F.E.2b")])
    talks.dossiers(dossier(0, observer()))
    assert kinds(talks) == {"O": ("observer", day(0))}
    assert companions(talks.ledger)["O"].known_at_activation
    assert familiarity(talks.ledger, PILOT, "O") == 20


def test_an_observer_knows_only_the_pilot():
    talks = Talks()
    talks.evidence.read_log([mission(number, aircraft="F.E.2b") for number in (-3, 4, 6)])
    talks.dossiers(*(
        dossier(number, companion("A", missions=number), observer("O", missions=number),
                observer("P", missions=number)) for number in (0, 9)
    ))
    pairs = {event.aggregate_id for event in talks.current("days_together")}
    assert {pair for pair in pairs if "O" in pair.split("|")} == {"|".join(sorted((PILOT, "O")))}
    assert familiarity(talks.ledger, PILOT, "O") == 29
    # Nothing says that he flew with the pilot.
    assert [event.key_parts[0] for event in talks.current("shared_missions")] == ["a"]


def test_an_observer_talks_only_while_the_squadron_flies_two_seaters():
    talks = Talks()
    talks.dossiers(dossier(0, observer()))
    talks.chance = (0, 0, 0)
    for number in range(1, 40, 4):
        fly(talks, number)
    met = {offer.encounter for offer, _ in offers(talks.ledger, day(40)) if offer.speaker == "O"}
    assert met and not met & {SHORT_TABLE, IN_A_FIGHT}
    talks = Talks()
    talks.dossiers(dossier(0, observer()))
    fly(talks, 1)
    talks.chance = (0, 0, 0)
    for number in range(5, 40, 4):
        fly(talks, number, "Nieuport 11")
    assert "O" in kinds(talks)
    assert "O" not in {offer.speaker for offer, _ in offers(talks.ledger, day(40))}


def test_an_observer_never_stayed_on_the_ground_by_deduction():
    talks = Talks()
    talks.dossiers(dossier(0, observer()))
    talks.evidence.flights[day(1), "10:00", "f.e.2b"] = FlightRecord("RFC-11-A", (("Cy Cole", False),))
    fly(talks, 1, took_off=3, landed=1, landed_home=True, result=DOWN)
    assert all(offer.speaker != "O" for offer, _ in offers(talks.ledger, day(1)) if offer.encounter == SHORT_TABLE)


def as_pilots() -> Talks:
    """A story written before the Dossier told the observers from the pilots."""
    talks = Talks()
    talks.dossiers(dossier(0, companion("O")))
    talks.chance = (0, 3000, 0)
    fly(talks, 5, "Nieuport 11")
    assert talks.last(5)[0].speaker == "O" and talks.last(5)[1] == OPEN
    return talks


def learn(talks: Talks) -> None:
    talks.evidence.dossiers[:] = [dossier(0, observer())]
    talks.update()


def test_an_older_story_withdraws_an_observer_who_was_not_answered():
    talks = as_pilots()
    learn(talks)
    assert kinds(talks) == {}
    assert OPEN not in {state for _, state in offers(talks.ledger, day(5))}
    fly(talks, 20)
    assert kinds(talks) == {"O": ("observer", day(20))}


def test_an_older_story_keeps_an_observer_who_was_answered():
    talks = as_pilots()
    talks.answer(5, 1)
    answered = [event for event in current_events(talks.ledger) if event.event_type == "encounter_resolved"]
    learn(talks)
    assert kinds(talks) == {"O": ("observer", day(0))}
    assert [event for event in current_events(talks.ledger) if event.event_type == "encounter_resolved"] == answered
    fly(talks, 20)
    assert kinds(talks) == {"O": ("observer", day(0))}


def test_the_death_of_an_observer_closes_his_offer():
    talks = Talks()
    talks.dossiers(dossier(0, observer()))
    talks.chance = (0, 5000, 0)
    fly(talks, 5)
    assert talks.last(5)[0].speaker == "O"
    talks.dossiers(dossier(6, observer(status="Killed")))
    assert talks.last(6)[1] == CLOSED


def test_an_observer_hears_nothing_while_the_squadron_flies_single_seaters():
    talks = Talks()
    talks.dossiers(dossier(0, observer()))
    fly(talks, 1)
    before = talks.on(20).regard("O", PILOT)
    fly(talks, 22, "Nieuport 11", result=DOWN)
    assert talks.on(22).regard("O", PILOT) == before
    assert not [memory for memory in talks.on(22).memories if memory.owner == "O"]
    fly(talks, 24, result=DOWN)
    assert talks.on(24).regard("O", PILOT) == before + 3


def test_the_observers_of_a_new_squadron_wait_for_its_two_seaters():
    talks = Talks()
    fly(talks, 1)
    fly(talks, 10, "Nieuport 11")
    talks.dossiers(dossier(20, observer("P")))
    fly(talks, 25, "Nieuport 11")
    talks.dossiers(dossier(30, observer("P", "Killed")))
    assert kinds(talks) == {}
    talks.dossiers(dossier(32, observer("Q")))
    fly(talks, 40)
    assert kinds(talks)["Q"] == ("observer", day(40))


@pytest.mark.parametrize("version", ["3.16", "3.17"])
def test_a_database_of_an_earlier_step_gains_the_role(tmp_path, version):
    path = tmp_path / "careers.db"
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("INSERT INTO pilots (id, name) VALUES ('p', 'Fictional Ash')")
        connection.execute("INSERT INTO squad_members (id, pilotId) VALUES ('m', 'p')")
        connection.execute("ALTER TABLE squad_members DROP COLUMN role")
        if version == "3.16":
            connection.execute("DROP TABLE mission_other_airmen")
        connection.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (version,))
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT id, role FROM squad_members").fetchall() == [("m", None)]
        assert connection.execute("SELECT COUNT(*) FROM mission_other_airmen").fetchone() == (0,)
        assert connection.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == (SCHEMA_VERSION,)
