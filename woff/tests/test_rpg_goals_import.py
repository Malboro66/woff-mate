"""The goals of the pilot through the complete import, and the medals of the dated Dossiers. Data is invented."""
from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from ..database import DatabaseManager
from ..rpg_events import current_events
from ..rpg_goals import GIVEN_UP, MET, MISSED, chosen
from ..version import SCHEMA_VERSION
from .rpg_career import day
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _physical_lines
from .test_rpg_import import Game, claimed, confirmed, flight, rows

RECORDS = "SELECT campaign_date, status, medals FROM dossier_records ORDER BY campaign_date, rowid"


class Goals(Game):
    def states(self, number: int, *medals: str) -> None:
        """A Dossier that states these medals for the pilot."""
        year, month, date = day(number).split("-")
        lines = _physical_lines()
        lines[6], lines[7], lines[8], lines[34] = date, month, year, "In Service"
        lines[19:19 + len(medals)] = medals
        self.read("Pilot1Dossier.txt", _encode_dossier(lines, "Pilot1Dossier.txt"))

    @property
    def rpg(self):
        return self.engine.rpg

    def goals(self) -> list[tuple[str, str, str]]:
        return [(one.name, one.end, one.ended) for one in chosen(current_events(self.ledger))]

    def key(self) -> str:
        return chosen(current_events(self.ledger))[-1].key

    def states_now(self) -> list[tuple]:
        return rows(self.db, "SELECT * FROM rpg_states ORDER BY owner, person, state")


@pytest.fixture
def game(tmp_path):
    game = Goals(tmp_path)
    yield game
    game.db.close()


def test_the_dated_record_keeps_the_medals(game):
    game.states(0)
    game.states(1, "Fictional Star;1/9/1916", "Null", "Fictional Cross", "N/A", "Spare")
    game.states(1, "Fictional Star;1/9/1916", "Null", "Fictional Cross", "N/A", "Spare")
    assert rows(game.db, RECORDS) == [
        (day(0), "In Service", ""), (day(1), "In Service", "Fictional Cross\nFictional Star")]


def test_a_database_of_schema_322_gains_the_medals_of_its_current_dossier(game):
    game.states(0, "Fictional Cross")
    game.activate()
    before = [event for event in game.ledger]
    game.db.close()
    with closing(sqlite3.connect(game.database_path)) as connection, connection:
        connection.execute("ALTER TABLE dossier_records DROP COLUMN medals")
        connection.execute("UPDATE meta SET value = '3.22' WHERE key = 'schema_version'")
        connection.execute("UPDATE dossier_records SET content_digest = 'dossier-record-v1:old'")
    for _ in range(2):  # Migrated, then opened again.
        DatabaseManager(game.database_path).close()
    game.open()
    assert SCHEMA_VERSION == "3.23"
    assert rows(game.db, "SELECT value FROM meta WHERE key = 'schema_version'") == [("3.23",)]
    assert rows(game.db, "PRAGMA integrity_check") == [("ok",)] and rows(game.db, "PRAGMA foreign_key_check") == []
    assert rows(game.db, RECORDS) == [(day(0), "In Service", None)]
    game.read("Pilot1Dossier.txt")
    game.read("Pilot1Dossier.txt")
    assert rows(game.db, RECORDS) == [(day(0), "In Service", None), (day(0), "In Service", "Fictional Cross")]
    # The old medal is no news, and the story is the same.
    assert game.ledger == before


def test_a_goal_from_the_choice_to_its_end(game):
    game.states(0)
    game.activate()
    assert "a medal" in {one.name for one in game.db.rpg_worlds.possible_goals(game.pilot)}
    game.rpg.set_goal(game.pilot, "one victory")
    with pytest.raises(ValueError, match="not possible"):
        game.rpg.set_goal(game.pilot, "a medal")
    game.claims(claimed(3))
    game.log(flight(3))
    assert game.goals() == [("one victory", "", "")]
    game.log(flight(3), confirmed(3, 5))
    assert game.goals() == [("one victory", MET, day(5))]
    assert ("goal met, within reach", 5) in rows(
        game.db, "SELECT rule, amount FROM rpg_changes WHERE state = 'morale' AND rule LIKE 'goal%'")
    ledger, states = game.ledger, game.states_now()
    game.read("Pilot1Log.txt")
    game.db.rpg_worlds.rebuild(game.pilot)
    assert (game.ledger, game.states_now()) == (ledger, states)


def test_a_medal_and_a_goal_given_up(game):
    game.states(0)
    game.activate()
    game.rpg.set_goal(game.pilot, "a medal")
    game.states(4, "Fictional Cross")
    game.rpg.set_goal(game.pilot, "one victory")
    game.log(flight(6))
    game.rpg.give_up_goal(game.pilot, game.key())
    assert game.goals() == [("a medal", MET, day(4)), ("one victory", GIVEN_UP, day(6))]
    with pytest.raises(ValueError, match="not open"):
        game.rpg.give_up_goal(game.pilot, game.key())


def test_a_goal_that_was_missed(game):
    game.states(0)
    game.activate()
    game.rpg.set_goal(game.pilot, "one victory")
    game.log(flight(30), flight(31))
    assert game.goals() == [("one victory", MISSED, day(31))]


def test_a_story_of_older_rules_has_no_goals(game):
    game.states(0)
    game.activate()
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = 4")
    with pytest.raises(ValueError, match="other rules"):
        game.db.rpg_worlds.possible_goals(game.pilot)
    with pytest.raises(ValueError, match="other rules"):
        game.rpg.set_goal(game.pilot, "one victory")
    game.rpg.adopt_ruleset(game.pilot)
    game.rpg.set_goal(game.pilot, "one victory")
    assert game.goals() == [("one victory", "", "")]
