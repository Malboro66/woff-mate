"""The social RPG through the complete import, from the files of the game. Data is invented."""
from __future__ import annotations

import random
import shutil
import sqlite3
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import pytest

from ..campaign_engine import CampaignEngine
from ..database import DatabaseManager
from ..handler import FileProcessor
from ..ingestion.outcome import ProcessingStatus
from ..parsers.pilot_data_parser import WoFFPilotDataParser
from ..repositories import rpg_world as rpg_world_module
from ..repositories.rpg_tables import RPG_TABLES
from ..rpg_companions import companions
from ..rpg_condition import project_condition
from ..rpg_encounters import OPEN, offers
from ..rpg_events import RULESET_VERSION, current_events
from ..rpg_grief import losses
from ..rpg_ground_crew import GROUND_CREW, MECHANIC, crew_list
from ..rpg_import import RpgImport, mission_record
from .rpg_career import day, drawn_by_key
from .test_dossier_parser import _encode_dossier
from .test_issue96_observed_partial_roster import _member, _physical_lines
from .test_pilot_death_evidence import AT_HOME, DIED, FORCED, LANDED, NEVER_GOING, SHOT
from .test_rpg_world import catalogue_draw, contents, rows

DAMAGED = "  Aircraft lightly damaged, 2 days to repair."
STATES = ("fatigue", "morale", "stress")
A, B = ("Alex", "Able"), ("Blair", "Baker")


def _date(number: int) -> date:
    return date.fromisoformat(day(number))


def flight(number: int, report: str = LANDED, *, hour: str = "10", month: str = "",
           marker: str = "", task: str = "OP") -> str:
    on = _date(number)
    return ";".join([
        f"{on.day}/", f"{month or on.month}/", str(on.year), f"{hour}h", "00", "Flanders",
        "Bertincourt", task, "SE.5a", marker, "45", "100", "SE5a", "No. 56 Squadron",
        "troops", "Synthetic target", "N50", "E2", "", report,
    ]) + ";\n"


def confirmed(mission_day: int, number: int) -> str:
    flown, on = _date(mission_day), _date(number)
    return (
        f"{on.day}/;{on.month}/;{on.year};18h;00;Confirmation Received of Claim submitted on: "
        f"{flown.day}/;{flown.month}/;{flown.year};10h;00;Flanders;Bertincourt;OP;SE.5a;1;"
        "Albatros D.III;He fell. Status : Confirmed;50;SE5a;No. 56 Squadron;AlbDIII;x;;y;z;w\n"
    )


def claimed(number: int, decision: str = "") -> str:
    on = _date(number)
    return (
        f"{on.day};{on.month};{on.year};10;00;Flanders;Bertincourt;OP;SE.5a;1;"
        f"Albatros D.III;He fell. {decision};Albatros\n"
    )


def member(name: tuple[str, str], status: str = "In Service", missions: int = 10,
           born: str = "1894") -> str:
    fields = _member("Flight Lieutenant", *name, status=status).split(";")
    fields[11], fields[18] = str(missions), born
    return ";".join(fields)


class Game:
    """The files that the game writes, and the importer that reads them."""

    slot = 1
    """The career whose Dossier and log are written."""

    def __init__(self, base: Path, name: str = "career",
                 draw: Callable[[str, int, int], list[int]] = catalogue_draw) -> None:
        self.folder = base / name
        self.folder.mkdir()
        self.database_path = str(base / f"{name}.sqlite")
        self.draw = draw
        self.clock = "2026-01-01"
        self.open()

    def open(self) -> None:
        self.db = DatabaseManager(self.database_path)
        self.engine = CampaignEngine(self.db)
        self.engine.rpg = RpgImport(self.db, self.draw, lambda: self.clock)
        self.processor = FileProcessor(
            self.db, self.engine, stability_timeout=0.1, stability_interval=0.001
        )

    def give(self, name: str, data: bytes | None = None) -> ProcessingStatus:
        path = self.folder / name
        if data is not None:
            path.write_bytes(data)
        return self.processor.process(str(path), "modified").status

    def read(self, name: str, data: bytes | None = None) -> None:
        assert self.give(name, data) is ProcessingStatus.SUCCESS

    def dossier(self, number: int, *members: str, status: str = "In Service",
                name: str = "Synthetic", missions: int = 1) -> None:
        on = _date(number)
        lines = _physical_lines()
        lines[4], lines[6], lines[7], lines[8] = name, str(on.day), str(on.month), str(on.year)
        lines[34], lines[46], lines[60] = status, str(missions), "0"
        lines[65] = lines[113] = "N/A"
        for place, text in enumerate(members):
            lines[63 + 2 * place] = text
        lines[81] = str(len(members))
        self.read(f"Pilot{self.slot}Dossier.txt", _encode_dossier(lines, f"Pilot{self.slot}Dossier.txt"))

    def log(self, *records: str) -> None:
        self.read(f"Pilot{self.slot}Log.txt", self.source(*records))

    def claims(self, *records: str) -> None:
        self.read("Pilot1Claims.txt", self.source(*records))

    def formation(self, number: int, *names: str, squadron: str = "No. 56 Squadron") -> None:
        """What mission.log says about the flight of 10:00 on one date."""
        on = _date(number)
        units = "".join(
            '<Unit Type="SE5a" PilotFirstName="{}" PilotLastName="{}"/>'.format(*name.split())
            for name in names
        )
        self.read("mission.log", (
            f'2026/01/01 10:00:00 SIM MAIN\n<Mission><Params Date="{on.month}/{on.day}/{on.year}" Time="10:00"/>'
            f'<AirFormation SquadName="{squadron}"><Unit Type="SE5a" IsPlayer="y"/>{units}</AirFormation>'
            "</Mission>\n").encode())

    @staticmethod
    def source(*records: str) -> bytes:
        return f"{len(records)}\n{''.join(records)}".encode("cp1252")

    @property
    def pilot(self) -> str:
        [(pilot,)] = rows(self.db, "SELECT id FROM pilots WHERE id <> 'other'")
        return pilot

    def activate(self) -> None:
        self.engine.rpg.activate(self.pilot)

    @property
    def world(self) -> str:
        stored = self.db.rpg_worlds.find(self.pilot)
        assert stored is not None
        return stored.world.world_id

    @property
    def ledger(self) -> list:
        return self.db.rpg_worlds.ledger(self.world)

    def person(self, name: tuple[str, str]) -> str:
        [(person,)] = rows(
            self.db, "SELECT id FROM squad_members WHERE fName = ? AND sName = ?", *name
        )
        return person

    def value(self, state: str, owner: str, person: str = "") -> int:
        [(value,)] = rows(
            self.db, "SELECT value FROM rpg_states WHERE worldId = ? AND owner = ? "
            "AND person = ? AND state = ?", self.world, owner, person, state,
        )
        return value

    def pilot_states(self) -> tuple[int, ...]:
        return tuple(self.value(state, self.pilot) for state in STATES)

    def memories(self, name: tuple[str, str]) -> set[str]:
        return {kind for (kind,) in rows(
            self.db, "SELECT kind FROM rpg_memories WHERE owner = ?", self.person(name)
        )}

    def current(self, event_type: str) -> list:
        return [event for event in current_events(self.ledger) if event.event_type == event_type]


@pytest.fixture
def game(tmp_path: Path) -> Iterator[Game]:
    made = Game(tmp_path)
    yield made
    made.db.close()


FLIGHTS = (flight(1), flight(3, SHOT))


def played(game: Game) -> Game:
    """The complete career of the evaluation catalogue."""
    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(flight(1))
    game.claims(claimed(1))
    game.log(*FLIGHTS)
    game.log(*FLIGHTS, confirmed(1, 4))
    game.dossier(10, member(A, missions=12), member(B, "Killed"))
    return game


@pytest.mark.usefixtures("only_draws")
def test_con_01_one_complete_career(tmp_path):
    game = Game(tmp_path)
    expected = [(0, 75, 0), (12, 80, 6), (22, 68, 30), (15, 72, 24), (0, 67, 15)]
    seen = []
    game.dossier(0, member(A), member(B))
    game.activate()
    seen.append(game.pilot_states())
    game.log(flight(1))
    game.claims(claimed(1))
    seen.append(game.pilot_states())
    game.log(*FLIGHTS)
    seen.append(game.pilot_states())
    game.log(*FLIGHTS, confirmed(1, 4))
    seen.append(game.pilot_states())
    game.dossier(10, member(A, missions=12), member(B, "Killed"))
    seen.append(game.pilot_states())
    assert seen == expected

    alex, blair = game.person(A), game.person(B)
    assert game.value("familiarity", *sorted((alex, game.pilot))) == 32
    assert game.value("familiarity", *sorted((alex, blair))) == 20
    assert game.value("regard", alex, game.pilot) == 59
    assert (game.value("priority", alex), game.value("credit", alex)) == (50, 50)
    assert game.memories(A) == {"companion killed", "pilot shot down", "claim confirmed"}
    assert not game.current("trait_changed")
    # The flight and the hard landing were considered, and the second one has an offer.
    assert [event.facts["encounter"] for event in game.current("encounter_considered")] == [0, 4]
    assert len(current_events(game.ledger)) == 25
    game.db.close()


def test_con_02_a_corrected_result(game):
    played(game)
    crash = FORCED + " Your machine crashed."
    game.log(flight(1), flight(3, crash), confirmed(1, 4))
    assert game.pilot_states() == (0, 67, 13)
    assert game.value("regard", game.person(A), game.pilot) == 56
    assert "pilot shot down" not in game.memories(A)


def test_evt_01_evt_04_con_03_nothing_new_in_what_was_already_read(game, tmp_path):
    played(game)
    before = contents(game.db)
    game.clock = "2027-06-01"
    for name in ("Pilot1Claims.txt", "Pilot1Log.txt", "Pilot1Dossier.txt"):
        game.read(name)
    game.log(confirmed(1, 4), *reversed(FLIGHTS))
    assert contents(game.db) == before

    # Another folder with the same files is the same career once the importer says so.
    game.db.close()
    moved = tmp_path / "moved"
    shutil.move(game.folder, moved)
    game.folder = moved
    connection = sqlite3.connect(game.database_path)
    with connection:
        connection.execute(
            "UPDATE pilot_slot_bindings SET campaign_namespace = ?",
            (FileProcessor(game.db, game.engine)._dependent_binding_key(
                str(moved / "Pilot1Log.txt"), "Pilot1Log.txt")[0],),
        )
    connection.close()
    game.open()
    for name in ("Pilot1Dossier.txt", "Pilot1Log.txt", "Pilot1Claims.txt"):
        game.read(name)
    assert contents(game.db) == before


@pytest.mark.parametrize("seed", range(6))
def test_evt_19_con_03_the_import_order_does_not_matter(tmp_path, seed):
    """What each file states by itself, read in any order after the activation."""
    steps: list[Callable[[Game], None]] = [
        lambda game: game.log(flight(1)),
        lambda game: game.log(*FLIGHTS),
        lambda game: game.log(*FLIGHTS, confirmed(1, 4)),
        lambda game: game.claims(claimed(1)),
        lambda game: game.dossier(5, member(A, missions=11), member(B)),
        lambda game: game.dossier(10, member(A, missions=12), member(B, "Killed")),
    ]

    def result(name: str, order: list) -> list:
        game = Game(tmp_path, name)
        game.dossier(0, member(A), member(B))
        game.activate()
        for step in order:
            step(game)
        names: dict[str, str] = {game.pilot: "P", game.person(A): "A", game.person(B): "B"}
        states = sorted(
            (names.get(owner, owner), names.get(person, person), state, value)
            for owner, person, state, value in rows(
                game.db, "SELECT owner, person, state, value FROM rpg_states "
                "WHERE state != 'familiarity'")
        )
        # A pair has one row, in the order of the random identities.
        pairs = sorted(
            (sorted(names.get(one, str(one)) for one in (owner, person)), value)
            for owner, person, value in rows(
                game.db, "SELECT owner, person, value FROM rpg_states "
                "WHERE state = 'familiarity'")
        )
        game.db.close()
        return [states, pairs]

    shuffled = steps[:]
    random.Random(seed).shuffle(shuffled)
    assert result("shuffled", shuffled) == result("ordered", steps)


@pytest.mark.parametrize("source", ["Pilot1Log.txt", "Pilot1Dossier.txt"])
def test_evt_20_a_failed_projection_saves_nothing_of_the_import(game, monkeypatch, source):
    played(game)
    tables = [name for (name,) in rows(
        game.db, "SELECT name FROM sqlite_master WHERE type = 'table'")]

    def everything() -> dict:
        return {name: sorted(rows(game.db, f"SELECT * FROM {name}"), key=repr) for name in tables}

    before = everything()
    save = rpg_world_module.RpgWorldRepository._save_projections

    def fail(self, *arguments) -> None:
        save(self, *arguments)
        raise sqlite3.DatabaseError("injected failure")

    monkeypatch.setattr(rpg_world_module.RpgWorldRepository, "_save_projections", fail)

    def bring() -> None:
        if source == "Pilot1Log.txt":
            game.log(*FLIGHTS, flight(12))
        else:
            game.dossier(12, member(A, missions=14), member(B, "Killed"))

    with pytest.raises(AssertionError):
        bring()
    assert everything() == before
    monkeypatch.undo()
    bring()
    assert everything()["rpg_events"] != before["rpg_events"]


def test_con_05_the_clock_of_the_computer_changes_nothing(game):
    played(game)
    before = contents(game.db)
    game.clock = "2199-12-31"
    game.db.close()
    game.open()
    for name in ("Pilot1Dossier.txt", "Pilot1Log.txt", "Pilot1Claims.txt"):
        game.read(name)
    assert contents(game.db) == before


def test_con_06_a_mission_without_a_valid_date(tmp_path):
    late, direct = Game(tmp_path, "late"), Game(tmp_path, "direct")
    for game in (late, direct):
        game.dossier(0, member(A))
        game.activate()
    before = contents(late.db)
    invalid = late.source(flight(1), flight(3, SHOT, month="13"))
    assert late.give("Pilot1Log.txt", invalid) is not ProcessingStatus.SUCCESS
    assert contents(late.db) == before
    late.log(*FLIGHTS)
    direct.log(*FLIGHTS)
    assert late.pilot_states() == direct.pilot_states() != (0, 75, 0)
    for game in (late, direct):
        game.db.close()


def test_con_07_a_member_without_complete_identity(game):
    """The importer refuses such a Dossier. Older versions stored the member by his name."""
    game.dossier(0, member(A))
    with game.db.transaction() as connection:
        connection.execute(
            "INSERT INTO squad_members (id, pilotId, fName, sName, status) "
            "VALUES ('old', ?, 'Blair', 'Baker', 'Killed')", (game.pilot,),
        )
    game.activate()
    before = contents(game.db)
    with pytest.raises(AssertionError):
        game.dossier(4, member(A), member(B, "Killed", born="Null"))
    assert contents(game.db) == before
    game.dossier(5, member(A))
    # He is still in the roster, and takes no part in the story.
    assert rows(game.db, "SELECT status FROM squad_members WHERE id = 'old'") == [("Killed",)]
    people = {event.aggregate_id for event in game.current("character_created")}
    assert people == {game.person(A), *GROUND_CREW}
    assert game.memories(A) == set()
    assert game.pilot_states() == (0, 75, 0)


def test_con_08_another_position_in_the_roster(game):
    game.draw = drawn_by_key
    game.engine.rpg = RpgImport(game.db, drawn_by_key, lambda: game.clock)
    game.dossier(0, member(A), member(B))
    game.activate()
    game.log(*FLIGHTS)
    people = companions(game.ledger)
    regard = game.value("regard", game.person(A), game.pilot)
    game.dossier(3, member(B), member(A))
    assert companions(game.ledger) == people
    assert game.value("regard", game.person(A), game.pilot) == regard
    assert game.memories(A) == {"pilot shot down"}


def test_con_09_a_recorded_wound_replaces_the_simulated_injury(tmp_path):
    def draw(key: str, count: int, highest: int) -> list[int]:
        return [39, 99] if count == 2 else catalogue_draw(key, count, highest)

    game = Game(tmp_path, draw=draw)
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1, SHOT))
    assert game.pilot_states() == (27, 62, 27)
    before = rows(game.db, "SELECT * FROM rpg_mission_records")
    game.dossier(1, member(A), status="Wounded")
    assert game.pilot_states() == (17, 45, 47)
    assert rows(game.db, "SELECT * FROM rpg_mission_records") == before
    game.db.close()


def test_con_10_the_diary_changes_nothing(game):
    played(game)
    before = contents(game.db)
    with game.db.transaction() as connection:
        connection.execute("UPDATE diary_entries SET narrative = 'I was killed.'")
    game.read("Pilot1Log.txt")
    with game.db.transaction() as connection:
        connection.execute("DELETE FROM diary_entries")
    game.read("Pilot1Log.txt")
    assert contents(game.db) == before


def test_con_12_the_records_of_the_game_are_those_of_a_career_without_the_rpg(
    tmp_path, monkeypatch
):
    """The roster, claims, losses, totals, diary and present values do not change."""
    active, plain = Game(tmp_path, "active"), Game(tmp_path, "plain")
    monkeypatch.setattr(plain, "activate", lambda: None)
    queries = [
        "SELECT name, rank, status, missions, claimsCount, skill, reputation FROM pilots",
        "SELECT rank, fName, sName, status, missions, skill, morale FROM squad_members ORDER BY 3",
        "SELECT date, time, missionType, result, claimsCount FROM missions ORDER BY 1, 2",
        "SELECT date, time, enemyType, confirmed FROM victories ORDER BY 1, 2",
        "SELECT entry_date, narrative FROM diary_entries ORDER BY 1, 2",
        "SELECT campaign_date, missions, status, rank FROM dossier_records ORDER BY 1",
        "SELECT fatigue, morale, stress FROM pilot_rpg_stats",
    ]
    found = []
    for game in (active, plain):
        random.seed(1)  # The present formulas and the diary use the shared generator.
        played(game)
        found.append([rows(game.db, query) for query in queries])
    assert found[0] == found[1]
    assert all(found[0])
    assert not any(contents(plain.db).values())
    names = {person.name for key, person in companions(active.ledger).items()
             if key in GROUND_CREW}
    assert len(names) == 2
    assert not names & {" ".join(row[1:3]) for row in found[0][1]}
    for game in (active, plain):
        game.db.close()


def test_con_14_a_new_career_in_the_same_slot(game):
    played(game)
    old, before = game.pilot, contents(game.db)
    (game.folder / "Pilot1Log.txt").unlink()
    (game.folder / "Pilot1Claims.txt").unlink()
    game.dossier(0, member(A), member(B), name="Another")
    [(new,)] = rows(game.db, "SELECT id FROM pilots WHERE id != ?", old)
    game.log(flight(2))
    # The new career has no social RPG until its own activation.
    assert game.db.rpg_worlds.find(new) is None
    assert contents(game.db) == before

    world = game.engine.rpg.activate(new)
    first = game.db.rpg_worlds.find(old)
    assert first is not None
    assert contents(game.db, world=first.world.world_id) == {
        table: found for table, found in before.items()
    }
    assert rows(
        game.db, "SELECT state, value FROM rpg_states WHERE worldId = ? AND owner = ? "
        "AND person = '' ORDER BY state", world.world_id, new,
    ) == [("fatigue", 0), ("morale", 75), ("stress", 0)]
    assert not rows(game.db, "SELECT 1 FROM rpg_memories WHERE worldId = ?", world.world_id)


def test_con_15_direct_evidence_replaces_a_deduction(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1, LANDED + (
        " Kommandant Report: A total of 3 machines took off successfully. "
        "1 machines landed safely! We managed to shoot down some enemy aircraft!"
    )))
    assert game.pilot_states() == (12, 71, 12)
    before = rows(game.db, "SELECT * FROM rpg_mission_records")
    game.claims(claimed(1))
    assert game.pilot_states() == (12, 76, 12)
    [event] = game.current("mission_flown")
    assert (event.revision, event.facts["contact"]) == (2, "certain")
    assert rows(game.db, "SELECT * FROM rpg_mission_records") == before
    assert rows(game.db, "SELECT status FROM squad_members") == [("In Service",)]


# ── Activation ──


def test_activation_begins_on_the_latest_known_date(game):
    game.dossier(2, member(A))
    game.log(flight(1), flight(4))
    game.activate()
    stored = game.db.rpg_worlds.find(game.pilot)
    assert stored is not None
    assert (stored.world.activation, stored.projected_at) == (day(4), day(4))
    assert game.pilot_states() == (0, 75, 0)
    # What was flown before stays out, also when the file is read again.
    game.log(flight(1), flight(4), flight(5))
    assert [event.effective_at for event in game.current("mission_flown")] == [day(5)]
    with pytest.raises(ValueError, match="already has"):
        game.activate()


@pytest.mark.parametrize("latest", ["Dossier", "claim", "Dossier of an older version"])
def test_every_known_date_counts_for_the_activation(game, latest):
    game.dossier(2 if latest == "claim" else 6, member(A))
    game.log(flight(1), flight(4))
    if latest == "claim":
        game.claims(claimed(6))
    elif latest == "Dossier":
        # An older copy read later is now the last one, but not the latest.
        game.dossier(2, member(A))
    else:
        # Stored before each Dossier left a dated record.
        with game.db.transaction() as connection:
            connection.execute("DELETE FROM dossier_record_members")
            connection.execute("DELETE FROM dossier_records")
    game.activate()
    stored = game.db.rpg_worlds.find(game.pilot)
    assert stored is not None and stored.world.activation == day(6)
    game.log(flight(1), flight(4), flight(6))
    assert not game.current("mission_flown")


def test_the_dates_of_another_career_do_not_count(game):
    game.dossier(2, member(A))
    pilot = game.pilot
    with game.db.transaction() as connection:
        connection.execute(
            "INSERT INTO pilots (id, name, startDate) VALUES ('other', 'Other', ?)", (day(20),)
        )
        connection.execute(
            "INSERT INTO dossier_records (id, pilotId, campaign_date, content_digest) "
            "VALUES ('r', 'other', ?, 'd')", (day(20),)
        )
        for table in ("missions", "victories"):
            connection.execute(
                f"INSERT INTO {table} (id, pilotId, date) VALUES ('x', 'other', ?)", (day(20),)
            )
        # An older version could store a date in the form of the game.
        connection.execute(
            "INSERT INTO missions (id, pilotId, date) VALUES ('y', ?, ?)",
            (pilot, _date(5).strftime("%d/%m/%Y")),
        )
    assert game.engine.rpg.activate(pilot).activation == day(5)


def test_activation_takes_the_write_lock_before_it_reads(game, monkeypatch):
    game.dossier(0, member(A))
    other = sqlite3.connect(game.database_path, timeout=0)
    create = game.db.rpg_worlds.create

    def locked(*arguments):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("DELETE FROM rpg_events")
        return create(*arguments)

    monkeypatch.setattr(game.db.rpg_worlds, "create", locked)
    game.activate()
    other.close()


def test_activation_needs_a_date(game):
    with game.db.transaction() as connection:
        connection.execute("INSERT INTO pilots (id, name) VALUES ('p', 'No date')")
    with pytest.raises(ValueError, match="date"):
        game.engine.rpg.activate("p")
    assert not any(contents(game.db).values())


def test_a_failed_activation_leaves_no_world(game, monkeypatch):
    game.dossier(0, member(A))

    def fail(*_: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    monkeypatch.setattr(rpg_world_module.RpgWorldRepository, "_save_projections", fail)
    with pytest.raises(sqlite3.DatabaseError):
        game.activate()
    assert not any(contents(game.db).values())


def test_the_ground_crew_belong_to_the_service_and_take_no_known_name(tmp_path):
    # The first free name is always drawn.
    game = Game(tmp_path, draw=lambda key, count, highest: [0] * count)
    crew = crew_list("Germany")
    first, last = crew.names[0].split()
    game.dossier(0, member((first, last)))
    with game.db.transaction() as connection:
        connection.execute("UPDATE pilots SET nation = 'Germany', name = ?", (crew.names[1],))
        # A name of another career is free.
        connection.execute(
            "INSERT INTO pilots (id, name) VALUES ('other', ?)", (crew.names[3],)
        )
        connection.execute(
            "INSERT INTO squad_members (id, pilotId, fName, sName) VALUES ('m', 'other', ?, ?)",
            tuple(crew.names[4].split()),
        )
    [(pilot,)] = rows(game.db, "SELECT id FROM pilots WHERE id != 'other'")
    world = game.engine.rpg.activate(pilot, [crew.names[2]])
    ledger = game.db.rpg_worlds.ledger(world.world_id)
    people = companions(ledger)
    assert {people[person].name for person in GROUND_CREW} == set(crew.names[3:5])
    [mechanic] = [event for event in ledger if event.event_type == "character_created"
                  and event.aggregate_id == MECHANIC]
    assert mechanic.facts["title"] == crew.mechanic
    game.db.close()


def test_the_draws_of_the_application_stay_inside_their_limits(game):
    game.engine.rpg = RpgImport(game.db)
    game.dossier(0, member(A))
    game.activate()
    game.log(*(flight(number) for number in range(1, 20)))
    draws = [event.facts["draws"] for event in game.current("mission_flown")]
    assert len({tuple(pair) for pair in draws}) > 1
    assert all(0 <= value <= 99 for pair in draws for value in pair)
    assert all(event.recorded_at.endswith("+00:00") for event in game.ledger)


# ── What a file states ──


def test_the_decisions_of_the_claims_file(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1), flight(2), flight(3))
    game.claims(claimed(1, "Status : Confirmed"), claimed(2, "Status : Rejected"), claimed(3))
    decisions = {
        event.key_parts[0]: event.facts["decision"] for event in game.current("claim_decided")
    }
    assert decisions == {day(1): "confirmed", day(2): "rejected"}


def test_a_confirmation_keeps_its_own_date_and_time(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1), confirmed(1, 4))
    assert rows(
        game.db, "SELECT missionDate, missionTime, date, time FROM rpg_confirmation_records"
    ) == [(day(1), "10:00", day(4), "18:00")]


def test_silence_does_not_deny_what_the_report_said(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1, LANDED + " We managed to shoot down some enemy aircraft!"))
    before = contents(game.db)
    game.log(flight(1))
    assert contents(game.db) == before


@pytest.mark.parametrize(
    ("report", "marker", "result", "home", "damaged"),
    [
        (LANDED, "", "Completed", True, None),
        (LANDED + DAMAGED, "", "Completed", True, True),
        ("Final Status: Your Observer is relieved - you landed back at your home field.", "",
         "Completed", True, None),
        (SHOT, "", "Shot Down", False, None),
        (SHOT, DIED, "Shot Down — Died in Line of Duty", False, None),
        (FORCED, "", "Force-Landed (Friendly Lines)", False, None),
        (NEVER_GOING, "", "Never Got Going", False, None),
        (AT_HOME, "", "Never Got Going", False, None),
        # Wording that was never observed: the importer stores a result, the RPG does not.
        ("Synthetic mission.", "", "", None, None),
        ("Final Status: You landed somewhere.", "", "", None, None),
        ("A crash occurred.", "", "", None, None),
        ("The pilot was killed.", "", "", None, None),
        ("Unknown words.", DIED, "Died in Line of Duty", None, None),
    ],
)
def test_only_an_observed_wording_gives_a_result(report, marker, result, home, damaged):
    parser = WoFFPilotDataParser()
    assert parser.parse_bytes(Game.source(flight(1, report, marker=marker)), "Pilot1Log.txt")
    record = mission_record(parser.missions[0])
    assert (record.result, record.landed_home, record.damaged) == (result, home, damaged)
    # Only a stated fate in unknown words leaves the imported mission without a result.
    assert bool(parser.missions[0].result) is (report != "Final Status: You landed somewhere.")
    assert record.raw_type == "OP"


def test_a_report_read_in_part_does_not_correct_a_known_result(game):
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(3, SHOT))
    before = contents(game.db)
    game.log(flight(3, "Words never seen."))
    assert contents(game.db) == before


def test_what_changes_nothing_calculates_nothing(game, monkeypatch):
    played(game)
    calls = []
    save = rpg_world_module.RpgWorldRepository._save_projections
    monkeypatch.setattr(
        rpg_world_module.RpgWorldRepository, "_save_projections",
        lambda self, *arguments: (calls.append(1), save(self, *arguments)),
    )
    for name in ("Pilot1Dossier.txt", "Pilot1Log.txt", "Pilot1Claims.txt"):
        game.read(name)
    assert calls == []
    game.log(*FLIGHTS, confirmed(1, 4), flight(11))
    assert calls == [1]


def test_every_table_is_filled_by_an_import(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    played(game)
    game.formation(1, "Cy Cole")
    assert all(contents(game.db, *RPG_TABLES).values())


# ── Encounters and flight companions ──


def _airmen(game: Game) -> list[str]:
    return sorted(known.name for known in companions(game.ledger).values() if known.kind == "flight companion")


def _flights(game: Game, *numbers: int, names: tuple[str, ...] = ("Cy Cole",)) -> None:
    for place, number in enumerate(numbers, start=1):
        game.log(*map(flight, numbers[:place]))
        game.formation(number, *names)


def test_the_formation_of_mission_log_gives_companions(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real  PILOT"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3, names=("Cy Cole", "Real Pilot", "Alex Able"))
    # The real pilot and the man of the Dossier are not made again.
    assert _airmen(game) == ["Cy Cole"]
    before = contents(game.db)
    game.formation(3, "Cy Cole", "Real Pilot", "Alex Able")
    game.log(flight(1), flight(2), flight(3))
    assert contents(game.db, "rpg_events") == {"rpg_events": before["rpg_events"]}
    game.db.rpg_worlds.rebuild(game.pilot)
    assert contents(game.db, "rpg_states") == {"rpg_states": before["rpg_states"]}
    game.db.close()


@pytest.mark.parametrize("answer", [None, lambda squadron: []])
def test_formations_wait_for_the_files_of_the_real_pilots(game, answer):
    game.engine.rpg.real_pilots = answer
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3)
    assert _airmen(game) == [] and rows(game.db, "SELECT * FROM rpg_flight_records") == []
    asked = []
    game.engine.rpg.real_pilots = lambda squadron: (asked.append(squadron), ["Real Pilot"])[1]
    game.log(*map(flight, (1, 2, 3, 5)))
    assert _airmen(game) == ["Cy Cole"] and set(asked) == {"No. 56 Squadron"}
    game.db.close()


def test_enc_8_a_flight_of_two_careers_counts_for_nobody(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    game.log(flight(1))
    with game.db.transaction() as connection:
        connection.execute("INSERT INTO pilots (id, name) VALUES ('other', 'Another')")
        columns = [row[1] for row in connection.execute("PRAGMA table_info(missions)")]
        copied = ", ".join({"id": "'copy'", "pilotId": "'other'"}.get(name) or name for name in columns)
        connection.execute(f"INSERT INTO missions SELECT {copied} FROM missions LIMIT 1")
    game.formation(1, "Cy Cole")
    assert rows(game.db, "SELECT * FROM rpg_flight_records") == []
    game.db.close()


def _another_career(game: Game, *numbers: int) -> None:
    """The same flights, reported by the PilotLog of another career."""
    with game.db.transaction() as connection:
        connection.execute("INSERT INTO pilots (id, name) VALUES ('other', 'Another')")
        columns = [row[1] for row in connection.execute("PRAGMA table_info(missions)")]
        copied = ", ".join({"id": "'copy' || id", "pilotId": "'other'"}.get(name) or name for name in columns)
        for number in numbers:
            connection.execute(
                f"INSERT INTO missions SELECT {copied} FROM missions WHERE date = ?",
                (_date(number).isoformat(),))


def test_enc_8_the_formation_of_another_career_takes_the_place_of_none(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3)
    for number in (1, 2, 3):
        game.formation(number, "Zed Zane")
    assert _airmen(game) == ["Cy Cole"]
    _another_career(game, 1, 2, 3)
    game.log(*map(flight, (1, 2, 3, 4)))
    assert _airmen(game) == [] and rows(game.db, "SELECT * FROM rpg_flight_records") == []
    game.db.close()


def test_two_missions_that_differ_in_the_task_keep_the_import(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3)
    game.log(flight(1), flight(1, task="LINE PATROL"), flight(2), flight(3), flight(4))
    assert rows(game.db, "SELECT COUNT(*) FROM missions") == [(5,)]
    assert len(game.db.rpg_worlds.flights(game.world)) == 2
    game.db.close()


def test_an_answer_first_drops_what_another_career_made_ambiguous(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3, 4)
    offer, state = offers(game.ledger, "1999-01-01")[-1]
    assert offer.speaker.startswith("airman:")
    _another_career(game, 1, 2, 3)
    with pytest.raises(ValueError, match="not open"):
        game.engine.rpg.answer(game.pilot, offer.key, 1)
    assert _airmen(game) == [] and offers(game.ledger, game.ledger[-1].effective_at)[-1][1] != "open"
    game.db.close()


def test_enc_32_a_pilot_marked_as_historical(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3, names=("Cy Cole", "Fictional Birch(HA)"))
    assert _airmen(game) == ["Cy Cole"]
    assert ("Fictional Birch", 1) in rows(game.db, "SELECT name, historical FROM rpg_flight_records")
    game.db.close()


def test_a_mark_that_a_known_formation_gains_later_withdraws_the_man(game):
    game.engine.rpg.real_pilots = lambda squadron: ["Real Pilot"]
    game.dossier(0, member(A))
    game.activate()
    _flights(game, 1, 2, 3, names=("Cy Cole", "Fictional Birch"))
    assert _airmen(game) == ["Cy Cole", "Fictional Birch"]
    game.formation(3, "Cy Cole", "Fictional Birch(HA)")
    assert _airmen(game) == ["Cy Cole"]
    before = contents(game.db)
    game.formation(3, "Cy Cole", "Fictional Birch(HA)")
    assert contents(game.db) == before
    game.db.close()


def test_a_career_that_fails_does_not_stop_the_others(game, monkeypatch):
    asked = []

    def update(pilot, read, *, advance):
        asked.append(pilot)
        if pilot == "one":
            raise sqlite3.OperationalError("synthetic")

    monkeypatch.setattr(game.db.rpg_worlds, "careers_flying", lambda day, time: ["one", "two"])
    monkeypatch.setattr(game.engine.rpg, "_update", update)
    with pytest.raises(sqlite3.OperationalError, match="synthetic"):
        game.engine.rpg.flight_recorded("1916-09-02", "10:00")
    assert asked == ["one", "two"]


@pytest.mark.usefixtures("only_draws")
def test_an_answer_is_kept_whole_or_not_at_all(game, monkeypatch):
    played(game)
    pilot, today = game.pilot, day(11)
    [(offer, state)] = offers(game.ledger, today)
    assert (offer.encounter, state) == (4, OPEN)
    before = contents(game.db)
    with pytest.raises(ValueError, match="no such answer"):
        game.engine.rpg.answer(pilot, offer.key, 4)
    monkeypatch.setattr(rpg_world_module.RpgWorldRepository, "_save_projections", _broken)
    with pytest.raises(sqlite3.DatabaseError):
        game.engine.rpg.answer(pilot, offer.key, 1)
    assert contents(game.db) == before
    monkeypatch.undo()
    regard = game.value("regard", MECHANIC, pilot)
    game.engine.rpg.answer(pilot, offer.key, 1)
    assert game.value("regard", MECHANIC, pilot) == regard + 6
    after = contents(game.db)
    with pytest.raises(ValueError, match="not open"):
        game.engine.rpg.answer(pilot, offer.key, 1)
    game.db.rpg_worlds.rebuild(pilot)
    assert contents(game.db) == after
    game.db.close()


def _broken(*_: object) -> None:
    raise sqlite3.DatabaseError("injected failure")


@pytest.mark.usefixtures("only_draws")
def test_a_career_that_receives_the_encounters_later(game):
    """A world of the first ruleset: nothing is offered about what was flown before the move."""
    played(game)
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = 1")
        connection.execute("DELETE FROM rpg_events WHERE eventType = 'encounter_considered'")
    game.engine.rpg.adopt_ruleset(game.pilot)
    [mark] = game.current("encounter_considered")
    assert (mark.effective_at, mark.facts["encounter"], mark.facts["begins"]) == (day(10), 0, True)
    game.log(*FLIGHTS, confirmed(1, 4), flight(12))
    assert offers(game.ledger, day(12)) == []
    game.log(*FLIGHTS, confirmed(1, 4), flight(12), flight(14, SHOT))
    assert [offer.encounter for offer, _ in offers(game.ledger, day(14))] == [4]
    game.db.close()


@pytest.mark.usefixtures("only_draws")
def test_a_career_that_receives_the_grief_later(game):
    """A world of the second ruleset: what happened before the move weighs as it did."""
    game.dossier(0, member(A), member(B))
    game.activate()
    game.dossier(2, member(A, "Killed"), member(B), missions=2)
    with game.db.transaction() as connection:
        connection.execute("UPDATE rpg_worlds SET rulesetVersion = 2")
        connection.execute("UPDATE rpg_events SET rulesetVersion = 2")
    before = game.ledger
    old = project_condition(before, day(8)).condition
    game.engine.rpg.adopt_ruleset(game.pilot)
    [mark] = game.current("rules_changed")
    assert (mark.effective_at, mark.facts) == (day(2), {"ruleset": RULESET_VERSION})
    assert game.ledger[:len(before)] == before and project_condition(game.ledger, day(8)).condition == old
    game.dossier(9, member(A, "Killed"), member(B, "Killed"), missions=3)
    assert [death.effective_at for death in losses(game.ledger).deaths] == [day(9)]
    stored = rows(game.db, "SELECT * FROM rpg_states ORDER BY 1, 2, 3, 4")
    game.db.rpg_worlds.rebuild(game.pilot)
    assert rows(game.db, "SELECT * FROM rpg_states ORDER BY 1, 2, 3, 4") == stored
    game.db.close()


def test_the_dossier_tells_the_observers_from_the_pilots(tmp_path):
    game = Game(tmp_path)
    lines = _physical_lines()
    for place, first in enumerate(("Abel", "Bruno")):
        lines[113 + place] = _member("Lieutenant", first, "Fictional", observer=True)
    dossier = _encode_dossier(lines, "Pilot1Dossier.txt")
    game.read("Pilot1Dossier.txt", dossier)
    roles = "SELECT fName, role FROM squad_members ORDER BY fName"
    told = [("Abel", "observer"), ("Alex", ""), ("Blair", ""), ("Bruno", "observer")]
    assert rows(game.db, roles) == told
    # After the migration no role is known, and the same Dossier is read again.
    with game.db.transaction() as connection:
        connection.execute("UPDATE squad_members SET role = NULL")
    game.db.close()
    game.open()
    game.read("Pilot1Dossier.txt", dossier)
    assert rows(game.db, roles) == told
    game.db.close()


@pytest.mark.parametrize("same", [True, False])
def test_a_story_learns_of_the_observers_after_the_migration(tmp_path, same):
    game = Game(tmp_path)
    lines = _physical_lines()
    lines[113] = _member("Lieutenant", "Abel", "Fictional", observer=True)
    name = "Pilot1Dossier.txt"
    game.read(name, _encode_dossier(lines, name))
    with game.db.transaction() as connection:
        connection.execute("UPDATE squad_members SET role = NULL")
    game.activate()
    assert "companion" in {known.kind for known in companions(game.ledger).values()}
    [(abel,)] = rows(game.db, "SELECT id FROM squad_members WHERE fName = 'Abel'")
    assert companions(game.ledger)[abel].kind == "companion"
    game.db.close()
    game.open()
    if not same:
        lines[47] = "7"
    game.read(name, _encode_dossier(lines, name))
    assert abel not in companions(game.ledger)
    game.db.close()


def test_a_story_that_begins_among_two_seaters_has_the_observers(tmp_path):
    game = Game(tmp_path)
    lines = _physical_lines()
    lines[113] = _member("Lieutenant", "Abel", "Fictional", observer=True)
    game.read("Pilot1Dossier.txt", _encode_dossier(lines, "Pilot1Dossier.txt"))
    game.log(flight(1).replace("SE.5a", "F.E.2b"))
    game.activate()
    assert [known.known_at_activation for known in companions(game.ledger).values()
            if known.kind == "observer"] == [True]
    before = game.ledger
    game.log(flight(1).replace("SE.5a", "F.E.2b"))
    assert game.ledger == before
    game.db.close()


def test_a_story_without_flights_is_repaired_by_its_unchanged_dossier(game, monkeypatch):
    """Without a flight, only the Dossier can bring the story back after its rules failed."""
    game.dossier(0, member(A))
    game.activate()

    def mistaken(*_: object) -> None:
        raise ValueError("injected mistake")

    with monkeypatch.context() as broken:
        broken.setattr(rpg_world_module, "derive", mistaken)
        game.dossier(1, member(A, "Killed"))
    assert rows(game.db, "SELECT projectedAt FROM rpg_worlds") == [(None,)]
    game.read("Pilot1Dossier.txt")
    assert rows(game.db, "SELECT projectedAt FROM rpg_worlds") == [(day(1),)]
    assert [event.facts["after"] for event in game.current("status_changed")
            if event.aggregate_id == game.person(A)][-1] == "killed"
    before = contents(game.db)
    game.read("Pilot1Dossier.txt")
    assert contents(game.db) == before
