"""What the window receives of the squadron story, and the two actions that change it. Data is invented."""
from __future__ import annotations

import logging
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from .. import rpg_grief, rpg_social, story_queries, story_service
from ..career_queries import CareerQueries
from ..career_views import (
    CareerStory,
    CompanionStory,
    OpenGoal,
    PilotGoals,
    StoryBand,
    StoryCause,
    StoryGoal,
    StoryMemory,
    StoryOwner,
    StoryState,
    StorySubject,
)
from ..database import DatabaseManager
from ..repositories import rpg_world as rpg_world_module
from ..rpg_condition import AFTERMATH, EFFECTS
from ..rpg_encounters import ENCOUNTERS, MARKS
from ..rpg_events import RULESET_VERSION
from ..rpg_import import RpgImport
from ..rpg_story import AT_REST, TracedChange, band_causes, moving_cause
from ..rpg_traits import ACE, BRAGGART, VETERAN
from ..story_service import StoryService
from ..ui_contracts import PilotId
from .rpg_career import day
from .test_rpg_import import (
    FLIGHTS,
    SHOT,
    A,
    B,
    Game,
    catalogue_draw,
    claimed,
    confirmed,
    flight,
    member,
    played,
    rows,
)


@pytest.fixture
def game(tmp_path: Path) -> Iterator[Game]:
    made = Game(tmp_path)
    yield made
    made.db.close()


def _connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def told(game: Game) -> CareerStory:
    story = CareerQueries(lambda: _connect(game.database_path)).story(PilotId(game.pilot))
    assert story is not None
    return story


def companion(story: CareerStory, name: tuple[str, str]) -> CompanionStory:
    return next(one for one in story.companions if one.name == " ".join(name))


def window_of(game: Game) -> closing[StoryService]:
    """The actions of the window on this database, which wait for their work when they close."""
    return closing(StoryService(game.database_path, lambda db: RpgImport(db, game.draw, lambda: game.clock)))


def on(number: int) -> date:
    return date.fromisoformat(day(number))


# ── Which part of a trace explains a state ──


def line(number: int, rule: str, amount: int, event: str = "", basis: str = "") -> TracedChange:
    return TracedChange(day(number), rule, amount, basis, event or f"{rule}-{number}")


def test_flights_count_together_and_the_strongest_cause_comes_first():
    trace = [line(1, "mission flown", 12, "m1"), line(1, "usual task", 0, "m1"),
             line(2, "mission flown", 12, "m2"), line(2, "shot down", 5, "m2"),
             line(3, "mission flown", 12, "m3")]
    flights, shot = band_causes("Tired", trace, {}, 2)
    assert (flights.kind, flights.count, flights.date) == ("flights", 3, day(1))
    assert (shot.kind, shot.date) == ("shot down", day(2))
    assert [cause.kind for cause in band_causes("Tired", trace, {}, 1)] == ["flights"]


def test_what_recovery_already_took_away_explains_nothing():
    trace = [line(1, "shot down", 25), line(5, "recovery", -25), line(6, "crash landing", 30)]
    [cause] = band_causes("Uneasy", trace, {}, 2)
    assert cause.kind == "crash landing"


@pytest.mark.parametrize("band", sorted(AT_REST))
def test_a_band_at_rest_needs_no_explanation(band):
    assert band_causes(band, [line(1, "shot down", 25)], {}, 3) == ()


def test_a_trait_explains_a_regard_only_as_far_as_the_regard_followed_it():
    influence = [line(2, ACE, 5)]
    assert band_causes("Friendly", [line(1, "promotion", 12)], {}, 3, influences=influence, held={ACE}) == (
        band_causes("Friendly", [line(1, "promotion", 12)], {}, 3))
    promoted, ace = band_causes("Friendly", [line(1, "promotion", 12), line(9, "return to rest", 5)], {}, 3,
                                influences=influence, held={ACE})
    assert promoted.kind == "promotion"
    assert (ace.kind, ace.trait, ace.held, ace.raised) == ("trait", ACE, True, True)
    [lost] = band_causes("Cold", [line(9, "return to rest", -5)], {}, 3, influences=[line(2, BRAGGART, -5)])
    assert (lost.trait, lost.held, lost.raised) == (BRAGGART, False, False)


def test_the_cause_of_a_change_is_the_strongest_in_its_direction():
    days = [line(3, "shot down", 25), line(3, "enemy contact", 4, basis="certain"), line(3, "recovery", -5)]
    assert moving_cause(5, 29, days, {}).kind == "shot down"
    assert moving_cause(5, 9, days[1:2], {}).kind == "certain enemy contact"
    # It went down although something raised it: that was time.
    assert moving_cause(30, 20, [line(3, "enemy contact", 4), line(3, "recovery", -14)], {}).kind == "recovery"
    assert moving_cause(30, 20, [], {}).kind == "recovery"


# ── The story of a stored career ──


def test_the_story_of_one_complete_career(tmp_path):
    game = played(Game(tmp_path))
    story = told(game)
    assert (story.state, story.begins_after, story.is_told) == (StoryState.ACTIVE, on(0), True)
    condition = story.condition
    assert condition is not None
    assert [state.band for state in (condition.fatigue, condition.morale, condition.stress)] == [
        "Rested", "Steady", "Calm"]
    # In the order of the squadron, with the ground crew at the end and their origin known.
    assert [(one.role, one.fictional) for one in story.companions] == [
        ("", False), ("", False), ("mechanic", True), ("adjutant", True)]
    alex, blair = companion(story, A), companion(story, B)
    assert alex.person == game.person(A) and alex.familiarity == "Acquainted"
    assert [(memory.kind, memory.person, memory.on, memory.band) for memory in alex.memories] == [
        ("companion killed", "Blair Baker", on(10), "Vivid"),
        ("pilot shot down", "", on(3), "Clear"), ("claim confirmed", "", on(4), "Faint")]
    # The dead keep the last regard, with the day when the death was known, and no memories.
    assert (blair.dead, blair.frozen_on, blair.memories) == (True, on(10), ())
    assert blair.regard is not None and alex.frozen_on is None
    game.db.close()


def test_the_last_flying_day_is_compared_with_the_day_before_it(game):
    game.dossier(0, member(A))
    game.activate()
    assert told(game).changes == ()  # Nothing was flown yet.
    game.log(flight(1))
    game.log(flight(1), flight(3, hour="08"), flight(3, SHOT))
    changes = {change.subject: change for change in told(game).changes}
    assert (changes[StorySubject.STRESS].before, changes[StorySubject.STRESS].now) == ("Calm", "Uneasy")
    cause = changes[StorySubject.STRESS].cause
    assert cause is not None and (cause.kind, cause.on) == ("shot down", on(3))
    # Two flights on that day: the pilot was rested before both.
    fatigue = changes[StorySubject.FATIGUE]
    assert (fatigue.before, fatigue.now) == ("Rested", "Tired")
    assert fatigue.cause is not None and (fatigue.cause.kind, fatigue.cause.count) == ("flights", 2)
    assert list(changes) == [StorySubject.STRESS, StorySubject.FATIGUE]


def test_a_trait_gained_in_the_last_flight_is_told_with_its_day(game):
    flown = [flight(number, hour=f"{hour:02d}") for number in range(1, 11) for hour in range(8, 13)]
    game.dossier(0, member(A))
    game.activate()
    game.log(*flown[:-1])
    assert told(game).traits == ()
    game.log(*flown)
    story = told(game)
    assert [(held.trait, held.gained_on) for held in story.traits] == [(VETERAN, on(10))]
    first = story.changes[0]
    assert (first.subject, first.before, first.now) == (StorySubject.TRAIT, "", VETERAN)
    assert first.cause is not None and first.cause.on == on(10)


@pytest.mark.parametrize("status", ["Killed", "Prisoner Of War", "Retired"])
def test_an_ended_career_keeps_its_people_and_no_condition(game, status):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1), flight(3, SHOT))
    assert told(game).changes
    game.dossier(5, member(A), status=status)
    story = told(game)
    assert (story.state, story.condition, story.changes) == (StoryState.ENDED, None, ())
    alex = companion(story, A)
    assert alex.regard is not None and alex.frozen_on == on(5) and alex.memories


def test_the_relationships_keep_the_day_when_the_career_ended(game):
    game.dossier(0, member(A))
    game.activate()
    game.dossier(5, member(A), status="Prisoner Of War")
    game.dossier(40, member(A), status="Retired")
    assert {one.frozen_on for one in told(game).companions} == {on(5)}


def test_the_count_of_flights_is_that_of_the_game_for_every_state(game):
    flown = [flight(number, hour=f"{hour:02d}", task=task) for number in (1, 2)
             for hour, task in ((8, "OP"), (9, "OP"), (10, "GA"), (11, "OP"), (12, "TF"), (13, "OP"))]
    game.dossier(0, member(A))
    game.activate()
    game.log(*flown)
    story = told(game)
    assert story.condition is not None
    counted = {cause.on: cause.count for state in (story.condition.fatigue, story.condition.stress)
               for cause in state.causes if cause.kind == "flights"}
    assert counted == {on(1): 12}
    assert {change.cause.count for change in story.changes
            if change.cause is not None and change.cause.kind == "flights"} <= {6}


def test_the_same_words_are_told_once(game):
    twice = [flight(1, SHOT, hour="09"), flight(1, SHOT, hour="11")]
    game.dossier(0, member(A))
    game.activate()
    game.log(*twice)
    story = told(game)
    assert story.condition is not None
    causes = [cause.kind for cause in story.condition.stress.causes]
    assert "shot down" in causes and len(causes) == len(set(causes))
    kinds = [memory.kind for memory in companion(story, A).memories]
    assert kinds == ["pilot shot down"]


def test_a_companion_already_dead_when_first_known_has_no_regard(game):
    game.dossier(0, member(A), member(B, "Killed"))
    game.activate()
    blair = companion(told(game), B)
    assert blair.dead and (blair.regard, blair.memories, blair.descriptors) == (None, (), ())


def test_two_companions_of_the_same_name_keep_their_own_story(game):
    game.dossier(0, member(A), member(B))
    game.activate()
    with game.db.transaction() as connection:
        connection.execute("UPDATE squad_members SET fName = 'Alex', sName = 'Able'")
    story = told(game)
    same = [one for one in story.companions if one.name == "Alex Able"]
    assert len(same) == 2 and same[0].person != same[1].person


def test_what_the_window_may_offer_without_a_story(game):
    game.dossier(0, member(A))
    assert (told(game).state, told(game).begins_after) == (StoryState.CAN_BEGIN, on(0))
    game.dossier(2, member(A), status="Killed")
    assert told(game) == CareerStory(PilotId(game.pilot), StoryState.ENDED_BEFORE)
    assert not rows(game.db, "SELECT * FROM rpg_worlds")
    pilot = game.pilot
    with game.db.transaction() as connection:
        for table in ("dossier_record_members", "dossier_records", "missions"):
            connection.execute(f"DELETE FROM {table}")
        connection.execute("UPDATE pilots SET status = 'In Service', startDate = NULL WHERE id = ?", (pilot,))
    assert told(game).state is StoryState.NO_DATE


def test_an_older_database_has_no_story_at_all(game):
    game.dossier(0, member(A))
    pilot = game.pilot
    with game.db.transaction() as connection:
        connection.execute("DROP TABLE rpg_worlds")
    assert CareerQueries(lambda: _connect(game.database_path)).story(PilotId(pilot)) is None


def test_a_story_that_cannot_be_read_says_so_and_logs_no_value(tmp_path, caplog):
    game = played(Game(tmp_path))
    with game.db.transaction() as connection:
        connection.execute("DELETE FROM rpg_states WHERE state = 'morale'")
    caplog.clear()  # The import has its own lines.
    with caplog.at_level(logging.WARNING, logger="WoFFWatch"):
        assert told(game) == CareerStory(PilotId(game.pilot), StoryState.UNREADABLE)
    assert "KeyError" in caplog.text and game.pilot not in caplog.text
    game.db.close()


def test_a_part_of_another_career_or_world_is_refused(tmp_path):
    game = played(Game(tmp_path))
    story = told(game)
    assert story.owner is not None
    for owner in (StoryOwner(story.career, "another"), StoryOwner(PilotId("another"), story.owner.world)):
        with pytest.raises(ValueError, match="another"):
            replace(story, companions=(replace(story.companions[0], owner=owner),))
    with pytest.raises(ValueError, match="another"):
        replace(story, career=PilotId("another"))
    game.db.close()


def test_a_story_is_read_again_only_after_a_change(game, monkeypatch):
    game.dossier(0, member(A))
    game.activate()
    calls = []
    whole = story_queries._Telling.story
    monkeypatch.setattr(story_queries._Telling, "story", lambda self: calls.append(1) or whole(self))
    queries = CareerQueries(lambda: _connect(game.database_path))
    first = queries.story(PilotId(game.pilot))
    assert queries.story(PilotId(game.pilot)) is first and len(calls) == 1
    game.log(*FLIGHTS)
    second = queries.story(PilotId(game.pilot))
    assert second != first and len(calls) == 2


def test_the_influence_of_a_trait_on_a_newcomer_is_traced(game):
    """Someone who arrives when the pilot is already known for something was influenced from his first day."""
    flown = [flight(number, hour=f"{hour:02d}") for number in range(1, 11) for hour in range(8, 13)]
    game.dossier(0, member(A))
    game.activate()
    game.log(*flown)
    game.dossier(12, member(A), member(B))
    traced = {(rule, state): amount for rule, state, amount in rows(
        game.db, "SELECT rule, state, amount FROM rpg_changes WHERE owner = ?", game.person(B))}
    assert traced[VETERAN, "regard"] == traced[VETERAN, "resting regard"] == rpg_social.INFLUENCE[VETERAN]


# ── The two actions of the player ──


def _everything(path: str) -> list[str]:
    """All rows, apart from the note of the schema version, which every opening writes again."""
    with closing(sqlite3.connect(path)) as connection:
        return sorted(line for line in connection.iterdump()
                      if "'schema_version'" not in line and "'last_updated'" not in line)


@pytest.fixture
def service(game: Game) -> Iterator[StoryService]:
    made = StoryService(game.database_path, lambda db: RpgImport(db, game.draw, lambda: game.clock))
    yield made
    made.close()


def test_the_story_begins_only_when_asked_and_avoids_the_names_of_the_squadron(tmp_path, game, service):
    game.dossier(0, member(A))
    career = game.pilot
    names = ("Synthetic Name",)
    assert service.begin(career, names).result(20) is True
    story = told(game)
    assert story.state is StoryState.ACTIVE and len(story.companions) == 3
    # The mechanic of this draw, once his name belongs to a pilot of the game, is somebody else.
    mechanic = next(one.name for one in story.companions if one.role == "mechanic")
    other = Game(tmp_path, "other")
    other.dossier(0, member(A))
    again = StoryService(other.database_path, lambda db: RpgImport(db, other.draw, lambda: other.clock))
    assert again.begin(other.pilot, (mechanic,)).result(20) is True
    assert mechanic not in {one.name for one in told(other).companions}
    again.close()
    other.db.close()


def test_a_beginning_that_fails_changes_nothing(game, caplog):
    game.dossier(0, member(A))
    before = _everything(game.database_path)

    def broken(key: str, count: int, highest: int) -> list[int]:
        raise sqlite3.OperationalError("injected failure of amount-42")

    failing = StoryService(game.database_path, lambda db: RpgImport(db, broken, lambda: game.clock))
    assert failing.begin(game.pilot).result(20) is False
    failing.close()
    assert _everything(game.database_path) == before
    assert "OperationalError" in caplog.text and "amount-42" not in caplog.text
    missing = StoryService(Path(game.database_path).with_name("missing.sqlite"))
    assert missing.begin(game.pilot).result(20) is False
    missing.close()
    assert not Path(game.database_path).with_name("missing.sqlite").exists()


def _backups(game: Game) -> list[Path]:
    return sorted(Path(game.database_path).parent.rglob(".woff-migration-backups/*"))


def test_newer_rules_wait_for_the_player_and_begin_with_a_backup(game, service, monkeypatch):
    game.dossier(0, member(A))
    game.activate()
    game.log(*FLIGHTS)
    career, old = game.pilot, _everything(game.database_path)
    for module in (rpg_world_module, story_queries, story_service):
        monkeypatch.setattr(module, "RULESET_VERSION", RULESET_VERSION + 1)
    monkeypatch.setitem(EFFECTS, "mission flown", (30, 0, 0))
    story = told(game)
    assert story.state is StoryState.NEWER_RULES and story.condition is not None
    assert story.changes == ()  # The old day cannot be calculated with other rules.
    assert _everything(game.database_path) == old and not _backups(game)

    with monkeypatch.context() as broken:
        broken.setattr(rpg_world_module.RpgWorldRepository, "_save_projections",
                       lambda *_: (_ for _ in ()).throw(sqlite3.DatabaseError("injected")))
        assert service.use_new_rules(career).result(20) is False
    assert _everything(game.database_path) == old and len(_backups(game)) == 1
    assert service.use_new_rules(career).result(20) is True
    assert told(game).state is StoryState.ACTIVE and len(_backups(game)) == 2
    with closing(DatabaseManager(str(_backups(game)[-1]))) as copy:
        assert rows(copy, "SELECT rulesetVersion FROM rpg_worlds") == [(RULESET_VERSION,)]


def test_the_choices_of_the_window_stay_outside_the_database(game, service, monkeypatch):
    game.dossier(0, member(A))
    career, before = game.pilot, _everything(game.database_path)
    assert not service.postponed(career) and not service.keeps_rules(career)
    service.postpone(career)
    service.keep_rules(career)
    assert _everything(game.database_path) == before
    again = StoryService(game.database_path)
    assert again.postponed(career) and again.keeps_rules(career)
    assert not again.postponed("another") and not again.keeps_rules("another")
    # The refusal was of these rules, not of every later ones.
    monkeypatch.setattr(story_service, "RULESET_VERSION", RULESET_VERSION + 1)
    assert not again.keeps_rules(career)
    again.close()
    for damaged in ("not json", "[]", '{"not_now": 3}'):
        Path(f"{game.database_path}.choices.json").write_text(damaged, encoding="utf-8")
        fresh = StoryService(game.database_path)
        assert not fresh.postponed(career)
        fresh.close()


# ── The sentences ──


def test_every_kind_of_the_rules_has_a_sentence(caplog):
    pytest.importorskip("PySide6")
    from ..p0_desktop import story_text as words

    kinds = (set(EFFECTS) | {name for _, name in AFTERMATH}) - {
        "mission flown", "usual task", "quiet task", "unknown task", "enemy contact"}
    kinds |= {"flights", "certain enemy contact", "probable enemy contact", "recovery"}
    for kind in kinds:
        said = words.condition_sentence(StoryCause(kind, True, on(1), "Alex Able"))
        assert said and "{" not in said, kind
    for kind in ("pilot shot down", "claim confirmed", "claim rejected", "companion killed", "pilot wounded",
                 "promotion", "recovery", "encounter", "overheard"):
        assert words.regard_sentence(StoryCause(kind, True, on(1), "Alex Able")), kind
    assert set(words._MEMORIES) == set(rpg_social.MEMORIES) | {"overheard"}
    assert set(words._TRAITS) == set(rpg_social.INFLUENCE)
    assert not caplog.records
    # The game does not date these facts: only the day when they were known is told.
    for kind in ("wounded", "companion killed", "claim confirmed", "claim rejected"):
        said = words.condition_sentence(StoryCause(kind, True, on(1), "Alex Able"))
        assert said is not None and " by 2 Sep 1916" in said and " on " not in said
    assert words.condition_sentence(StoryCause("invented kind", True, on(1))) is None
    assert words.condition_sentence(StoryCause("companion killed", True, on(1))) is None
    assert "invented kind" in caplog.text and len(caplog.records) == 2


def test_the_lines_of_the_encounters_are_those_of_the_definition():
    pytest.importorskip("PySide6")
    from ..p0_desktop.encounter_lines import CLOSED, LINES, lines_of

    folder = Path(__file__).resolve().parents[2] / "docs/architecture"
    definition = (folder / "rpg-encounters.md").read_text(encoding="utf-8")
    grief = (folder / "rpg-grief.md").read_text(encoding="utf-8")
    squadron = (folder / "rpg-squadron-morale.md").read_text(encoding="utf-8")
    goals = (folder / "rpg-personal-goals.md").read_text(encoding="utf-8")
    first = (definition[definition.index("## The twenty encounters"):definition.index("### Rules for the lines")]
             + grief[grief.index("## The four encounters"):grief.index("### Second openings and replies of grief")]
             + squadron[squadron.index("## Three encounters"):squadron.index("**21. ")]
             + goals[goals.index("## Three encounters"):goals.index("### Second openings and replies")])
    parts = re.split(r"^\*\*(\d+)\. ", first, flags=re.MULTILINE)
    rows = {int(row.split("|")[1]): row for row in (definition + grief + squadron + goals).splitlines() if re.match(r'\| \d+ \| "', row)}
    assert set(LINES) == set(ENCOUNTERS) == {int(number) for number in parts[1::2]} == set(rows)
    for number, text in zip(map(int, parts[1::2]), parts[2::2], strict=True):
        lines = LINES[number]
        assert re.findall(r'^\| "(.*?)" \|', text, flags=re.MULTILINE) == list(lines.answers), number
        assert f'"{lines.openings[0]}"' in text, number
        said = [lines.openings[1], *lines.replies, *(lines.own_way[key] for key in sorted(lines.own_way))]
        assert re.findall(r'"([^"]+)"', rows[number]) == said, number
        # The other exception of encounter 6 keeps the usual reply.
        assert set(lines.own_way) == set(ENCOUNTERS[number].exception) - ({1} if number == 6 else set())
    adjutant = lines_of(1, "adjutant")
    assert f'"{adjutant.answers[1]}"' in definition and f'"{adjutant.replies[1]}"' in definition
    assert set(CLOSED) == set(MARKS) and all(f"`{text}`" in definition for text in CLOSED.values())


# ── Grief ──


def test_the_story_names_whom_the_pilot_and_his_companions_mourn(game, monkeypatch):
    monkeypatch.setattr(rpg_grief, "CLOSE", 0)  # Everybody was close to everybody.
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(2, member(A), member(B))
    before = told(game)
    assert before.condition is not None and before.condition.mourning == "" and not any(one.mourning for one in before.companions)
    game.dossier(4, member(A), member(B, "Killed"))
    story = told(game)
    people = {one.name: one for one in story.companions}
    assert story.condition is not None and story.condition.mourning == "Blair Baker" == people["Alex Able"].mourning
    assert people["Blair Baker"].dead and people["Blair Baker"].mourning == ""
    assert all(one.mourning == "Blair Baker" for one in story.companions if one.role)
    game.dossier(40, member(A), member(B, "Killed"))
    over = told(game)
    assert over.condition is not None and over.condition.mourning == "" and not any(one.mourning for one in over.companions)


def test_the_largest_grief_is_named_and_only_for_a_man_who_is_there(game, monkeypatch):
    monkeypatch.setattr(rpg_grief, "CLOSE", 0)
    c = ("Casey", "Cole")
    men = [member(A), member(B), member(c)]
    game.dossier(0, *men)
    game.activate()
    game.dossier(4, member(A), member(B, "Killed"), member(c))
    game.dossier(7, member(A), member(B, "Killed"), member(c, "Killed"))
    story = told(game)
    assert story.condition is not None and story.condition.mourning == "Casey Cole"  # 20 days left, against 17.
    for number, status in ((8, "Missing"), (9, "Prisoner Of War"), (10, "Killed")):
        game.dossier(number, member(A, status), member(B, "Killed"), member(c, "Killed"))
        alex = next(one for one in told(game).companions if one.name == "Alex Able")
        assert alex.mourning == "", status


def test_nobody_is_in_mourning_once_the_career_is_over(game, monkeypatch):
    monkeypatch.setattr(rpg_grief, "CLOSE", 0)
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(4, member(A), member(B, "Killed"))
    assert any(one.mourning for one in told(game).companions)
    game.dossier(5, member(A), member(B, "Killed"), status="Killed")
    story = told(game)
    assert story.condition is None and not any(one.mourning for one in story.companions)


# ── The spirits of the squadron ──


def causes(story: CareerStory) -> list[tuple[str, str, date | None]]:
    assert story.squadron is not None
    return [(one.kind, one.person, one.on) for one in story.squadron.spirits.causes]


def test_the_squadron_is_told_with_what_lowered_it(game):
    c = ("Casey", "Cole")
    game.dossier(0, member(A), member(B), member(c))
    game.activate()
    game.dossier(2, member(A), member(B), member(c))
    steady = told(game)
    assert steady.squadron is not None and steady.squadron.spirits == StoryBand("Steady")
    assert steady.condition is not None and steady.condition.squadron == ""
    game.dossier(3, member(A), member(B, "Killed"), member(c))
    game.dossier(5, member(A), member(B, "Killed"), member(c, "Missing"))
    low = told(game)
    assert low.squadron is not None and low.squadron.spirits.band == "Subdued"
    assert causes(low) == [("companion killed", "Blair Baker", on(3)), ("companion missing", "Casey Cole", on(5))]
    assert low.condition is not None and low.condition.squadron == "weighs"
    # What came before the squadron was at rest again is no longer told.
    game.dossier(40, member(A, "Killed"), member(B, "Killed"), member(c, "Missing"))
    assert causes(told(game)) == [("companion killed", "Alex Able", on(40))]


def test_one_man_is_one_cause(game):
    men = [(name, "Cole") for name in ("Ada", "Ben", "Cyd", "Dan")]

    def state(number: int, *statuses: str) -> None:
        game.dossier(number, *(member(man, status) for man, status in zip(men, statuses, strict=True)))

    well = "In Service"
    state(0, well, well, well, well)
    game.activate()
    state(2, "Killed", "Killed", "Missing", well)
    state(4, "Killed", "Killed", "Killed", "Missing")
    assert set(causes(told(game))) == {
        ("companion killed", "Ada Cole", on(2)), ("companion killed", "Ben Cole", on(2)),
        ("companion killed", "Cyd Cole", on(4))}


def test_a_man_who_was_found_is_no_longer_a_loss(game):
    c = ("Casey", "Cole")
    game.dossier(0, member(A), member(B), member(c))
    game.activate()
    game.dossier(2, member(A, "Missing"), member(B, "Killed"), member(c))
    game.dossier(3, member(A), member(B, "Killed"), member(c, "Missing"))
    assert causes(told(game)) == [("companion killed", "Blair Baker", on(2)), ("companion missing", "Casey Cole", on(3))]


def test_a_story_of_newer_rules_shows_no_squadron(game):
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(3, member(A), member(B, "Killed"))
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = ?", (RULESET_VERSION + 1,))
    story = told(game)
    assert story.squadron is None and story.condition is not None and story.condition.squadron == ""


def test_grief_speaks_before_the_squadron_and_a_wounded_pilot_hears_neither(game, monkeypatch):
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(3, member(A), member(B, "Killed"), status="Wounded")
    wounded = told(game)
    assert wounded.squadron is not None and wounded.squadron.spirits.band == "Subdued"
    assert wounded.condition is not None and wounded.condition.squadron == ""
    monkeypatch.setattr(rpg_grief, "CLOSE", 0)
    game.dossier(4, member(A, "Killed"), member(B, "Killed"))
    mourning = told(game)
    assert mourning.condition is not None and mourning.condition.mourning and mourning.condition.squadron == ""


@pytest.mark.parametrize("status", ["Prisoner of War", "Killed"])
def test_no_squadron_while_he_is_a_prisoner_or_after_the_end(game, status):
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(3, member(A), member(B, "Killed"))
    game.dossier(4, member(A), member(B, "Killed"), status=status)
    assert told(game).squadron is None


def test_a_change_of_the_squadron_since_the_last_flight(game):
    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(flight(1), flight(3))
    game.dossier(3, member(A), member(B, "Killed"), missions=2)
    [change] = [one for one in told(game).changes if one.subject is StorySubject.SQUADRON]
    assert (change.before, change.now) == ("Steady", "Subdued")
    assert change.cause is not None and (change.cause.kind, change.cause.person) == ("companion killed", "Blair Baker")


def test_another_squadron_is_not_compared_with_the_one_before(game):
    def postings(*stated: tuple[int, str]) -> None:
        lines = []
        for number, squadron in stated:
            year, month, of_month = day(number).split("-")
            lines.append(f"{of_month}/;{month}/;{year};10h;00;Flanders;Savy;{squadron};SE.5a;SE5a;Transferred.;{squadron}\n")
        game.read("Pilot1Squads.txt", game.source(*lines))

    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(3, member(A), member(B, "Killed"))
    postings((0, "No. 56 Squadron"), (4, "No. 60 Squadron"))
    game.log(flight(4))
    story = told(game)
    assert story.squadron is not None and story.squadron.spirits == StoryBand("Steady")
    assert not [one for one in story.changes if one.subject is StorySubject.SQUADRON]


@pytest.mark.parametrize(("ruleset", "gains"), [(2, ("grief", "squadron", "goals")), (3, ("squadron", "goals")), (4, ("goals",))])
def test_an_older_story_says_which_rules_it_lacks(game, ruleset, gains):
    game.dossier(0, member(A))
    game.activate()
    assert told(game).gains == ()
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = ?", (ruleset,))
        connection.execute("UPDATE rpg_events SET rulesetVersion = ?", (ruleset,))
    story = told(game)
    assert story.gains == gains and story.squadron is None


def test_the_sentences_of_the_squadron_are_those_of_the_definition(caplog):
    pytest.importorskip("PySide6")
    from ..p0_desktop import story_text as words
    from ..p0_desktop.story import NEW_RULES

    folder = Path(__file__).resolve().parents[2] / "docs/architecture"
    text = " ".join((folder / "rpg-squadron-morale.md").read_text(encoding="utf-8").split())
    from ..rpg_squadron import WORDS

    for _, word in WORDS:
        assert f"`{words.squadron_sentence(word)}`" in text
    assert all(f"`{said}`" in text for said in (*words.WEIGHT.values(), NEW_RULES["squadron"]))
    for kind in ("companion missing", "companion captured", "companion wounded", "formation victory"):
        said = words.condition_sentence(StoryCause(kind, False, on(1), "Alex Able"))
        assert said is not None and f"`{words._CONDITION[kind]}`" in text
    assert not caplog.records


# ── What he has set himself ──


def goals(game: Game) -> PilotGoals:
    found = told(game).goals
    assert found is not None
    return found


def now(game: Game) -> OpenGoal:
    found = goals(game).current
    assert found is not None
    return found


def test_a_goal_from_the_choice_to_the_screen(game):
    queries = CareerQueries(lambda: _connect(game.database_path))

    def read() -> PilotGoals:  # The same window all the time, which keeps what did not change.
        story = queries.story(PilotId(game.pilot))
        assert story is not None and story.goals is not None
        return story.goals

    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(flight(1))
    offered = read()
    assert offered.current is None and offered.closed == ""
    assert {one.name: one.last_day for one in offered.possible}["three victories"] == on(61)
    assert "no companion lost, 15 days" not in {one.name for one in offered.possible}
    with window_of(game) as actions:
        assert actions.set_goal(game.pilot, "one victory").result(20)
        assert not actions.set_goal(game.pilot, "a promotion").result(20)
    chosen = read()
    assert chosen.possible == () and chosen.current is not None
    assert (chosen.current.goal.name, chosen.current.goal.last_day) == ("one victory", on(31))
    assert chosen.current.free and not chosen.current.overdue and chosen.current.count == chosen.current.waiting == 0
    # A claim whose mission is not in the log gives no event, and waits too.
    game.claims(claimed(3))
    waits = read().current
    assert waits is not None and waits.waiting == 1
    game.log(flight(3), flight(33))
    late = now(game)
    assert late.overdue and not late.free and (late.count, late.waiting) == (0, 1)
    game.log(flight(3), flight(33), confirmed(3, 5))
    story = told(game)
    assert story.goals is not None and story.goals.current is None and story.goals.closed == ""
    # The victory came before the last flight, so that card does not tell it.
    assert not [one for one in story.changes if one.subject is StorySubject.GOAL]


def test_the_end_of_a_goal_since_the_last_flight_and_the_names_of_the_men(game):
    men = [(name, "Cole") for name in ("Cyd", "Ada", "Ben")]
    game.dossier(0, *map(member, men))
    game.activate()
    [fifteen, _] = [one for one in goals(game).possible if "companion" in one.name]
    assert fifteen.men == ("Ada Cole", "Ben Cole", "Cyd Cole")
    with window_of(game) as actions:
        assert actions.set_goal(game.pilot, fifteen.name).result(20)
    assert now(game).goal == fifteen and now(game).kind == "companions"
    game.log(flight(2))
    game.dossier(3, member(men[0], "Killed"), member(men[1]), member(men[2]))
    lost = goals(game)
    assert lost.current is None and lost.closed == fifteen.name
    with window_of(game) as actions:
        assert actions.set_goal(game.pilot, "one victory").result(20)
    assert goals(game).closed == ""
    game.log(flight(2), flight(34))
    [change] = [one for one in told(game).changes if one.subject is StorySubject.GOAL]
    assert (change.before, change.now) == ("one victory", "missed")
    with window_of(game) as actions:
        assert actions.set_goal(game.pilot, "a promotion").result(20)
        key = now(game).key
        assert actions.give_up_goal(game.pilot, key).result(20)
        assert not actions.give_up_goal(game.pilot, key).result(20)
    assert goals(game).current is None and goals(game).possible


def test_flying_days_in_a_row_are_counted(game):
    game.dossier(0, member(A))
    game.activate()
    with window_of(game) as actions:
        assert actions.set_goal(game.pilot, "his own machine home").result(20)
    flown = [flight(number) for number in (1, 2, 3)]
    game.log(*flown)
    assert now(game).count == 3
    game.log(*flown, flight(4, SHOT), flight(5))
    assert now(game).count == 1


def test_no_goals_in_an_older_story_or_after_the_end(game):
    game.dossier(0, member(A))
    game.activate()
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = 4")
    assert told(game).goals is None
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = ?", (RULESET_VERSION,))
    game.dossier(2, member(A), status="Killed")
    assert told(game).goals is None


def test_the_sentences_of_the_goals_are_those_of_the_definition():
    pytest.importorskip("PySide6")
    from ..p0_desktop import story_text as words
    from ..p0_desktop.story import NEW_RULES
    from ..rpg_goals import GOALS

    folder = Path(__file__).resolve().parents[2] / "docs/architecture"
    text = " ".join((folder / "rpg-personal-goals.md").read_text(encoding="utf-8").split())
    assert words.GOALS.keys() == GOALS.keys()
    goal = StoryGoal("one victory", on(0), ("A", "B", "C"))
    rows = {line for kind in ("victories", "own machine", "companions") for count in (0, 1, 6) if count != 6 or kind == "own machine"
            for line in words.progress_lines(OpenGoal(goal, "", kind, count, count))}
    assert words.progress_lines(OpenGoal(goal, "", "victories", 2, 11)) == [
        "Two so far.", "More than ten claims are still waiting."]
    assert words.men_text(goal) == "These men count: A, B and C."
    said = {*words.GOALS.values(), *words.GOAL_ENDS.values(), words.WHAT_TO_DO, words.SET_HIMSELF, words.GOAL_OVERDUE,
            words.GOAL_CLOSED, words.LEAVE_FREE, words.LEAVE_LATER, NEW_RULES["goals"],
            *(one for one in rows if not one.startswith("Six claims"))}
    assert not [one for one in said if f"`{one}`" not in text]


# ── Encounters ──


@pytest.mark.usefixtures("only_draws")
def test_an_encounter_waits_for_an_answer_and_then_explains_what_it_changed(game, service):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1), flight(3, SHOT))
    [encounter] = told(game).encounters
    assert (encounter.encounter, encounter.role, encounter.opening, encounter.answer) == (4, "mechanic", 1, 0)
    assert encounter.name and encounter.closed == ("", "", "")
    assert service.answer(game.pilot, encounter.key, 3).result(20)
    story = told(game)
    [answered] = story.encounters
    assert (answered.key, answered.answer, answered.own_way) == (encounter.key, 3, False)
    mechanic = next(one for one in story.companions if one.role == "mechanic")
    assert StoryMemory("encounter", "", on(3), "Vivid") in mechanic.memories
    before = game.ledger
    assert not service.answer(game.pilot, encounter.key, 1).result(20)  # An answer is final.
    assert game.ledger == before


def test_a_talk_is_told_to_the_man_who_only_heard_of_it(game, monkeypatch):
    game.engine.rpg._draw = lambda key, count, highest: (
        [0, 5000, 0] if ":encounter:" in key else catalogue_draw(key, count, highest))
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1))
    [encounter] = told(game).encounters
    assert encounter.encounter == 18
    game.engine.rpg.answer(game.pilot, encounter.key, 1)
    kinds = {one.role: [memory.kind for memory in one.memories] for one in told(game).companions if one.role}
    assert kinds == {"mechanic": ["encounter"], "adjutant": ["overheard"]}


def test_two_talks_of_one_day_are_two_memories_of_the_adjutant(game, monkeypatch):
    places = iter(((0, 5000, 0), (0, 9999, 0)))
    game.engine.rpg._draw = lambda key, count, highest: (
        list(next(places)) if ":encounter:" in key else catalogue_draw(key, count, highest))
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1))
    game.log(flight(1), flight(3))
    game.log(flight(1), flight(3), flight(5))
    waiting = told(game).encounters
    assert [one.encounter for one in waiting] == [18, 20]
    game.engine.rpg.answer(game.pilot, waiting[0].key, 1)
    game.engine.rpg.answer(game.pilot, waiting[1].key, 3)
    story = told(game)
    adjutant = next(one for one in story.companions if one.role == "adjutant")
    assert {memory.kind for memory in adjutant.memories} == {"overheard", "encounter"}


def test_the_men_of_the_flights_are_told_apart_from_the_squadron(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    for number in (1, 2, 3):
        game.log(*map(flight, range(1, number + 1)))
        game.formation(number, "Cy Cole", "Real Pilot(HA)")
    [man] = [one for one in told(game).companions if one.from_flights]
    assert (man.name, man.role, man.absent, man.fictional) == ("Cy Cole", "", False, False)
    assert man.regard is not None and man.familiarity
    game.log(*map(flight, (1, 2, 3, 25)))
    [man] = [one for one in told(game).companions if one.from_flights]
    assert man.absent
    # From the day when a Dossier details that name, only the man of the Dossier is told.
    game.dossier(26, member(A), member(("Cy", "Cole")))
    assert not any(one.from_flights for one in told(game).companions)


def test_a_story_with_older_rules_shows_no_encounter(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1), flight(3, SHOT))
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = 1")
    story = told(game)
    assert story.state is StoryState.NEWER_RULES and story.encounters == ()


def test_a_scale_is_read_as_one_phrase():
    pytest.importorskip("PySide6")
    from ..p0_desktop.story_text import SCALES, scale_name

    assert scale_name("Body", SCALES["fatigue"], "Tired") == "Body: Tired. Second of four, from Rested to Exhausted."
    assert scale_name("Toward you", SCALES["regard"], "Close") == (
        "Toward you: Close. Fifth of five, from Hostile to Close.")
    assert StoryBand("Tired").causes == ()
