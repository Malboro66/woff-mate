"""What the review for Product Gate C found in the social RPG. Data is invented."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from ..database import DatabaseManager
from ..repositories.career_reader import CareerReader
from ..rpg_companions import familiarity
from ..rpg_condition import Condition
from ..rpg_encounters import (
    AWAKE,
    BACK,
    CLOSED,
    ENCOUNTERS,
    FAVOUR,
    HARD_LANDING,
    OPEN,
    QUIET_MAN,
    SHORT_TABLE,
    STILL_HANDS,
    _Campaign,
    consider,
    offers,
)
from ..rpg_events import CompanionRecord, current_events
from ..rpg_ground_crew import MECHANIC
from ..rpg_observers import flies_two_seaters
from ..rpg_traits import held_traits
from ..story_queries import story
from ..ui_contracts import PilotId
from .rpg_career import PILOT, companion, day, dossier, mission
from .test_pilot_death_evidence import SHOT as SHOT_DOWN
from .test_rpg_encounters import DOWN, Talks, career, hard_landing, with_dossier
from .test_rpg_import import A, B, Game, claimed, confirmed, flight, member
from .test_rpg_world import catalogue_draw, contents, rows

DOCUMENT = Path(__file__).parents[2] / "docs/architecture/rpg-encounters.md"
GRIEF = DOCUMENT.with_name("rpg-grief.md")
SQUADRON = DOCUMENT.with_name("rpg-squadron-morale.md")
GOALS = DOCUMENT.with_name("rpg-personal-goals.md")


@pytest.fixture
def game(tmp_path):
    made = Game(tmp_path)
    made.dossier(0, member(A), member(B))
    made.activate()
    yield made
    made.db.close()


def broken(monkeypatch, error: Exception) -> None:
    def fail(*_arguments):
        raise error

    monkeypatch.setattr("woff.repositories.rpg_world.derive", fail)


# ── A failure of the story never costs a record of the game ──


@pytest.mark.parametrize("error", [ValueError("rule"), KeyError("rule"), sqlite3.IntegrityError("rule")])
def test_a_failure_of_the_rules_keeps_the_import_and_the_story_catches_up(tmp_path, monkeypatch, error):
    def play(game: Game, *, fails: bool) -> dict:
        game.dossier(0, member(A), member(B))
        game.activate()
        game.log(flight(1))
        with monkeypatch.context() as patch:
            if fails:
                broken(patch, error)
            game.dossier(2, member(A, "Wounded"), member(B), missions=2)
            game.log(flight(1), flight(2, SHOT_DOWN), confirmed(2, 3))
            game.claims(claimed(2, "Confirmed"))
        assert rows(game.db, "SELECT COUNT(*) FROM missions") == [(2,)]
        assert rows(game.db, "SELECT COUNT(*) FROM victories") == [(1,)]
        assert (day(2),) in rows(game.db, "SELECT campaign_date FROM dossier_records")
        game.db.close()
        game.open()
        game.read("Pilot1Dossier.txt")
        game.read("Pilot1Log.txt")
        game.read("Pilot1Claims.txt")
        names = {game.pilot: "P", game.person(A): "A", game.person(B): "B"}
        # A pair of people has one row, in the order of their random identities.
        found = {
            (frozenset((names.get(owner, owner), names.get(person, person)))
             if state == "familiarity" else (names.get(owner, owner), names.get(person, person)), state): value
            for owner, person, state, value in rows(
                game.db, "SELECT owner, person, state, value FROM rpg_states")
        }
        game.db.close()
        return found

    late, direct = Game(tmp_path, "late"), Game(tmp_path, "direct")
    assert play(late, fails=True) == play(direct, fails=False)





def test_a_failed_story_changes_nothing_of_itself_and_the_same_file_repairs_it(game, monkeypatch):
    game.log(flight(1))
    before = contents(game.db)
    with monkeypatch.context() as patch:
        broken(patch, ValueError("rule"))
        game.dossier(2, member(A, "Wounded"), member(B), missions=2)
    after = contents(game.db)
    assert after["rpg_events"] == before["rpg_events"] and after["rpg_states"] == before["rpg_states"]
    game.read("Pilot1Dossier.txt")
    game.read("Pilot1Log.txt")  # It states nothing new, and still brings the story up to date.
    assert len(contents(game.db)["rpg_events"]) > len(before["rpg_events"])


def test_what_a_failed_story_read_is_not_forgotten(game, monkeypatch):
    with monkeypatch.context() as patch:
        broken(patch, ValueError("rule"))
        game.log(flight(1), confirmed(1, 2))
        game.claims(claimed(1, "Confirmed"))
    assert not game.current("mission_flown")
    game.dossier(4, member(A), member(B), missions=1)  # PilotLog and PilotClaims are not read again.
    assert [event.effective_at for event in game.current("mission_flown")] == [day(1)]
    assert len(game.current("claim_decided")) == 1


def test_a_story_that_waits_still_shows_what_it_knew(game, monkeypatch):
    game.log(flight(1), flight(2, SHOT_DOWN))
    with sqlite3.connect(game.database_path) as connection:
        connection.row_factory = sqlite3.Row
        told = story(CareerReader(connection), PilotId(game.pilot))
        broken(monkeypatch, ValueError("rule"))
        game.dossier(4, member(A), member(B), missions=2)
        assert rows(game.db, "SELECT projectedAt FROM rpg_worlds") == [(None,)]
        waiting = story(CareerReader(connection), PilotId(game.pilot))
    assert told is not None and waiting is not None
    assert waiting.condition == told.condition and waiting.encounters == told.encounters


def test_a_savepoint_that_fails_leaves_the_rest_of_the_transaction(tmp_path):
    db = DatabaseManager(str(tmp_path / "one.sqlite"))
    db._get_conn().execute("CREATE TABLE kept (value)")
    with db.transaction() as connection:
        connection.execute("INSERT INTO kept VALUES (1)")
        with pytest.raises(ValueError, match="inner"), db.savepoint(), db.transaction():
            connection.execute("INSERT INTO kept VALUES (2)")
            raise ValueError("inner")
        connection.execute("INSERT INTO kept VALUES (3)")
    assert rows(db, "SELECT value FROM kept") == [(1,), (3,)]
    with pytest.raises(RuntimeError), db.savepoint():
        pass
    db.close()


# ── Who no longer speaks ──


def squads(game: Game, *postings: tuple[int, str]) -> None:
    lines = []
    for number, squadron in postings:
        year, month, on = day(number).split("-")
        lines.append(f"{on}/;{month}/;{year};10h;00;Flanders;Savy;{squadron};SE.5a;SE5a;Transferred.;{squadron}\n")
    game.read("Pilot1Squads.txt", game.source(*lines))


def test_the_men_of_the_old_squadron_stay_there():
    talks = with_dossier()
    talks.evidence.transfers = (day(5),)
    talks.chance = (0, 0, 0)
    talks.fly(6)
    # Until a Dossier of the new squadron, nothing says who came along.
    assert talks.changes("A") == [(day(0), "unknown", "in service")]
    talks.dossiers(dossier(7, companion("C")))
    assert talks.changes("A")[1:] == [(day(7), "in service", "transferred")]
    [event] = [event for event in talks.current("status_changed")
               if event.aggregate_id == "A" and event.effective_at == day(7)]
    assert event.event_origin == "Deduction"
    for number in range(8, 60, 2):
        talks.fly(number)
    assert "A" not in {offer.speaker for offer, _ in offers(talks.ledger, day(60)) if offer.date > day(7)}


@pytest.mark.parametrize("squads_first", [True, False])
def test_pilotsquads_states_the_transfer_before_or_after_the_dossier(game, squads_first):
    def files() -> None:
        squads(game, (0, "No. 56 Squadron"), (5, "No. 60 Squadron"))

    game.log(flight(1))
    if squads_first:
        files()
    game.dossier(7, member(("Carl", "Cope")), missions=2)
    if not squads_first:
        files()
    [stayed] = [event for event in current_events(game.ledger)
                if event.event_type == "status_changed" and event.facts["after"] == "transferred"
                and event.aggregate_id == game.person(A)]
    assert stayed.effective_at == day(7)
    assert stayed.source_evidence == (("Dossier", day(7)), ("PilotSquads",))


@pytest.mark.parametrize(("before", "after", "stayed"), [
    ("RFC-56", "RAF-56", False),
    ("RNAS-10", "RAF-210", False),
    ("RFC-56", "RAF-60", True),
    ("Esc 112", "Esc 57", True),
    ("RNAS-10", "RAF-10", True),
])
def test_a_squadron_with_a_new_name_is_no_transfer(game, before, after, stayed):
    game.log(flight(1))
    squads(game, (0, before), (5, after))
    game.dossier(7, member(("Carl", "Cope")), missions=2)
    told = {event.facts["after"] for event in game.current("status_changed")
            if event.aggregate_id == game.person(A)}
    assert ("transferred" in told) is stayed


def test_the_story_keeps_the_transfers_of_pilotsquads(game):
    def dates() -> list[str]:
        return [event.effective_at for event in game.current("squadron_changed")]

    game.log(flight(1))
    first, second, third = "No. 56 Squadron", "No. 60 Squadron", "No. 85 Squadron"
    squads(game, (0, first), (5, second))
    assert dates() == [day(5)]
    # Back in the old squadron at the end of the same date.
    squads(game, (0, first), (5, second), (5, first), (8, third))
    assert dates() == [day(8)]
    ledger = game.ledger
    squads(game, (0, first), (5, second), (5, first), (8, third))
    assert game.ledger == ledger
    [moved] = game.current("squadron_changed")
    assert (moved.aggregate_type, moved.event_origin, moved.source_evidence) == (
        "character", "WoFF", (("PilotSquads", day(8)),))


def test_an_offer_of_the_old_squadron_closes():
    talks = with_dossier()
    talks.chance = (0, 3000, 0)
    talks.fly(1)
    assert talks.last(1)[0].speaker == "A"
    talks.evidence.transfers = (day(3),)
    talks.dossiers(dossier(4, companion("C")))
    assert talks.last(4)[1] == CLOSED


@pytest.mark.parametrize("records", [
    (dossier(7, companion("A"), companion("C")),),  # He came along.
    (dossier(7, companion("C")), dossier(9, companion("A"))),  # He came later.
    (dossier(7),),  # It details nobody.
    (dossier(4, companion("C")),),  # It is of the old squadron.
])
def test_who_did_not_stay_in_the_old_squadron(records):
    talks = with_dossier()
    talks.evidence.transfers = (day(5),)
    talks.dossiers(*records)
    assert talks.changes("A") == [(day(0), "unknown", "in service")]


def test_a_missing_line_without_a_transfer_says_nothing():
    talks = with_dossier()
    talks.dossiers(dossier(7, companion("C")))
    assert talks.changes("A") == [(day(0), "unknown", "in service")]


def test_the_dead_are_not_transferred():
    talks = with_dossier()
    talks.dossiers(dossier(2, companion("A", "Killed")))
    talks.evidence.transfers = (day(5),)
    talks.dossiers(dossier(7, companion("C")))
    assert talks.changes("A")[-1] == (day(2), "in service", "killed")


def test_an_observer_stops_when_the_squadron_changes_to_single_seaters():
    talks = Talks()
    talks.chance = (0, 5000, 0)
    talks.dossiers(dossier(0, CompanionRecord("O", "In Service", observer=True)))
    talks.log(mission(1, aircraft="B.E.2c"))
    offer, state = talks.last(1)
    assert (offer.speaker, state) == ("O", OPEN)
    talks.log(mission(2, aircraft="B.E.2c"))
    assert dict(offers(talks.ledger, day(2)))[offer] == OPEN
    talks.log(mission(3, aircraft="Nieuport 11"))
    assert dict(offers(talks.ledger, day(3)))[offer] == CLOSED
    talks.log(mission(4, aircraft="B.E.2c"))
    assert dict(offers(talks.ledger, day(4)))[offer] == CLOSED


def test_a_mission_without_a_date_says_nothing_of_the_squadron():
    assert not flies_two_seaters([("", "10:00", "b.e.2c")], day(3))


# ── Time ──


def test_two_readings_of_one_second_are_two_readings(tmp_path):
    def state(name: str, *, one_second: bool) -> str:
        def draw(key: str, count: int, highest: int) -> list[int]:
            return [0, 3000, 0] if ":encounter:" in key else catalogue_draw(key, count, highest)

        game, second = Game(tmp_path, name, draw), 0

        def then() -> None:
            nonlocal second
            second += not one_second
            game.clock = f"2026-01-01T00:00:{second:02d}+00:00"

        then()
        game.dossier(0, member(A))
        game.activate()
        then()
        game.log(flight(1))
        assert offers(game.ledger, day(1))[-1][0].speaker == game.person(A)
        then()
        game.dossier(3, member(A, "Wounded"), missions=2)
        then()
        game.dossier(3, member(A), missions=3)
        found = offers(game.ledger, day(3))[-1][1]
        game.db.close()
        return found

    assert state("slow", one_second=False) == state("fast", one_second=True) == CLOSED


@pytest.mark.parametrize("ending", [{"result": "Died in Line of Duty"}, {}])
def test_a_relationship_stops_at_the_death_of_the_pilot(ending):
    talks = with_dossier()
    talks.log(mission(6, **ending))
    if not ending:
        talks.dossiers(dossier(6, companion("A"), status="Killed", missions=9))
    known = familiarity(talks.ledger, PILOT, "A", day(6)), familiarity(talks.ledger, PILOT, MECHANIC, day(6))
    talks.dossiers(dossier(30, companion("A"), missions=12))
    assert (familiarity(talks.ledger, PILOT, "A"), familiarity(talks.ledger, PILOT, MECHANIC)) == known


def test_the_relationship_goes_on_when_a_later_dossier_corrects_the_death():
    talks = with_dossier()
    known = familiarity(talks.ledger, PILOT, "A")
    for number, status, grown in ((5, "Killed", 0), (10, "In Service", 0), (30, "In Service", 20)):
        talks.dossiers(dossier(number, companion("A"), status=status))
        assert familiarity(talks.ledger, PILOT, "A") == known + grown


def test_three_readings_in_one_second_have_three_times(game):
    game.log(flight(1))
    game.dossier(2, member(A, "Wounded"), member(B), missions=1)
    game.dossier(3, member(A), member(B), missions=1)
    game.log(flight(1), flight(4))
    times = [event.recorded_at for event in game.ledger]
    assert times == sorted(times) and len(set(times)) == 5


def test_a_dead_pilot_begins_no_story(tmp_path):
    game = Game(tmp_path)
    game.dossier(0, member(A), status="Killed")
    with pytest.raises(ValueError, match="ended"):
        game.activate()
    assert rows(game.db, "SELECT COUNT(*) FROM rpg_worlds") == [(0,)]
    game.db.close()


# ── The numbers of the approved document ──


def _documented() -> dict[int, list[tuple]]:
    text = DOCUMENT.read_text(encoding="utf-8")
    text = text[text.index("## The twenty encounters"):text.index("### Rules for the lines")]
    grief, squadron = GRIEF.read_text(encoding="utf-8"), SQUADRON.read_text(encoding="utf-8")
    text += grief[grief.index("**21. "):grief.index("## On screen")]
    # The first answer of 21 also gives the squadron something, in the text of its own document.
    given = re.search(r"^\*\*21\. .*?gives the squadron \+(\d+)", squadron, flags=re.MULTILINE)
    assert given is not None
    text += squadron[squadron.index("**25. "):squadron.index("**21. ")]
    goals = GOALS.read_text(encoding="utf-8")
    text += goals[goals.index("**28. "):goals.index("### Second openings and replies")]
    choices = {"S": "supportive", "N": "neutral", "D": "dismissive"}
    found = {}
    for part in re.split(r"\n\*\*(?=\d+\. )", "\n" + text)[1:]:
        answers, number = [], int(part.split(".")[0])
        for row in (line for line in part.splitlines() if line.startswith('| "')):
            cells = [cell.strip() for cell in row.strip("|").split("|")][1:]
            spirits = int(cells.pop(3)) if number in range(25, 28) else 0
            kind, regard, effects, marks = cells
            amount = re.match(r"[+-]?\d+", regard)
            assert amount is not None
            stated = {name: int(value) for name, value in re.findall(r"([Fms]) ([+-]\d+)", effects)}
            kept = [mark.strip() for mark in marks.split(",") if mark.strip()]
            answers.append((
                choices[kind], int(amount.group()), *(stated.get(name, 0) for name in "Fms"),
                "".join(mark for mark in kept if mark not in {"M", "G"}), "M" in kept, "G" in kept, spirits,
            ))
        found[number] = answers
    found[21][0] = (*found[21][0][:-1], int(given.group(1)))
    return found


def test_every_answer_changes_what_the_document_says():
    assert {number: [
        (answer.choice, answer.regard, answer.fatigue, answer.morale, answer.stress, answer.mark, answer.remembered,
         answer.eases, answer.squadron)
        for answer in encounter.answers
    ] for number, encounter in ENCOUNTERS.items()} == _documented()


def test_the_exceptions_of_the_document():
    # Read from the line "Exception" of each encounter.
    assert {number: (encounter.score, encounter.end, dict(encounter.exception))
            for number, encounter in ENCOUNTERS.items()} == {
        1: ("priority", "low", {3: -8}), 2: ("discipline", "high", {2: 3}), 3: ("priority", "high", {2: 5}),
        4: ("discipline", "high", {2: -1}), 5: ("priority", "high", {2: 2}), 6: ("credit", "high", {1: 1, 3: 0}),
        7: ("discipline", "high", {2: 2}), 8: ("sociability", "low", {2: 3}), 9: ("warmth", "low", {2: 3}),
        10: ("boldness", "high", {3: -4}), 11: ("discipline", "high", {1: 7}), 12: ("boldness", "high", {2: 3}),
        13: ("priority", "high", {1: 2}), 14: ("discipline", "high", {2: 3}), 15: ("warmth", "low", {1: 3}),
        16: ("sociability", "low", {1: 3}), 17: ("boldness", "high", {1: -1, 2: 6}), 18: ("priority", "high", {1: 4}),
        19: ("discipline", "high", {3: 0}), 20: ("credit", "high", {2: 0}),
        21: ("sociability", "low", {2: 3}), 22: ("priority", "high", {2: 2}), 23: ("warmth", "low", {3: 0}),
        24: ("discipline", "high", {3: 2}),
        25: ("sociability", "low", {2: 3}), 26: ("discipline", "high", {3: -1}), 27: ("discipline", "high", {3: 0}),
        28: ("credit", "high", {3: 0}), 29: ("discipline", "high", {2: 3}), 30: ("sociability", "low", {2: 3}),
    }


# ── The limits of when an encounter happens ──


def able(talks: Talks, encounter: int, number: int, condition: Condition | None = None) -> list:
    return _Campaign(talks.ledger, day(number)).triggers(
        encounter, day(number), day(0), condition or Condition(), {})


@pytest.mark.parametrize(("number", "waits"), [(15, True), (16, False)])
def test_an_event_waits_fourteen_days(number, waits):
    talks = career()
    talks.encounters = False
    talks.fly(1, result=DOWN)
    assert bool(able(talks, HARD_LANDING, number)) is waits


def test_the_latest_of_two_events_counts():
    talks = career()
    talks.encounters = False
    talks.fly(1, result=DOWN)
    talks.fly(2, result=DOWN)
    [trigger] = able(talks, HARD_LANDING, 2)
    assert trigger.cause == talks.current("mission_flown")[-1].event_key


@pytest.mark.parametrize(("draw", "comes"), [(4999, True), (5000, False)])
def test_the_limit_of_an_everyday_encounter(draw, comes):
    talks = career()
    talks.fly(1)  # The first date always brings somebody.
    talks.chance = (draw, 0, 0)
    talks.fly(2)
    talks.fly(4)
    assert (day(4) in {offer.date for offer, _ in offers(talks.ledger, day(4))}) is comes


@pytest.mark.parametrize(("encounter", "state", "outside", "inside"), [
    (STILL_HANDS, "stress", 49, 50), (QUIET_MAN, "morale", 50, 49),
])
def test_the_band_that_brings_an_encounter(encounter, state, outside, inside):
    talks = career()
    assert not able(talks, encounter, 1, Condition(**{state: outside}))
    assert able(talks, encounter, 1, Condition(**{state: inside}))


@pytest.mark.parametrize(("before", "comes"), [("Wounded", True), ("On Leave", False)])
def test_who_comes_back_from_hospital(before, comes):
    talks = career()
    talks.dossiers(dossier(2, status=before))
    talks.dossiers(dossier(4))
    assert bool(able(talks, BACK, 5)) is comes


@pytest.mark.parametrize(("choice", "comes"), [(1, True), (2, False), (3, False)])
def test_a_favour_is_returned_only_to_who_did_one(choice, comes):
    talks = with_dossier()
    talks.chance = (0, 7000, 0)
    talks.fly(1)
    assert talks.last(1)[0].encounter == AWAKE
    talks.answer(1, choice)
    assert bool(able(talks, FAVOUR, 7)) is comes


def test_turning_somebody_away_brings_no_favour():
    talks = career()
    talks.fly(1, took_off=3, landed=1, landed_home=True)
    assert talks.last(1)[0].encounter == SHORT_TABLE
    talks.answer(1, 3)
    assert able(talks, 10, 7) and not able(talks, FAVOUR, 7)


def test_a_memory_brings_one_encounter():
    talks = hard_landing()
    talks.answer(1, 3)
    talks.fly(4)  # The date after an offer brings nobody.
    talks.fly(7)
    assert talks.last(7)[0].encounter == 10
    assert not able(talks, 10, 9)


@pytest.mark.parametrize(("curt", "known"), [(6, False), (7, True)])
def test_seven_curt_answers_of_ten_make_him_aloof(curt, known):
    talks = career()
    for number in range(10):
        talks.resolve(number + 1, [], choice="dismissive" if number < curt else "neutral")
    assert ("Aloof" in held_traits(talks.ledger)) is known


def test_the_same_date_is_considered_once():
    talks = career()
    talks.fly(1)
    assert consider(talks.world, talks.ledger, talks.draw) == []
