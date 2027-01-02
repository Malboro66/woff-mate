"""The tables of the social RPG: worlds, evidence, events and projections. Data is invented."""
from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from .. import database as database_module
from .. import rpg_condition
from ..database import DatabaseManager
from ..repositories import rpg_world as rpg_world_module
from ..repositories.rpg_tables import PROJECTIONS, RPG_TABLES
from ..rpg_companions import companions, familiarity
from ..rpg_events import RULESET_VERSION, DossierRecord, Evidence, FlightRecord
from ..rpg_ground_crew import GROUND_CREW, MECHANIC, crew_list
from .rpg_career import (
    PILOT,
    Career,
    claim,
    companion,
    confirmation,
    day,
    dossier,
    drawn_by_key,
    mission,
    random_career,
)

TABLES = tuple(RPG_TABLES)


class StoredCareer:
    """A career whose evidence, events and states live in a database."""

    def __init__(
        self, db: DatabaseManager, pilot: str = PILOT, activation: int = 0, begin: bool = True,
        draw: Callable[[str, int, int], list[int]] = drawn_by_key,
    ) -> None:
        self.db, self.pilot, self.draw = db, pilot, draw
        with db.transaction() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO pilots (id, name) VALUES (?, ?)", (pilot, f"Pilot {pilot}")
            )
        if begin:
            self.world = db.rpg_worlds.create(pilot, day(activation), "RFC", "import")

    def update(self, read: Callable[[Evidence], None] | None = None) -> list:
        return self.db.rpg_worlds.update(self.pilot, read, self.draw, "import")

    def log(self, *records) -> list:
        return self.update(lambda evidence: evidence.read_log(
            [item for item in records if hasattr(item, "raw_type")],
            [item for item in records if not hasattr(item, "raw_type")],
        ))

    def claims(self, *records) -> list:
        return self.update(lambda evidence: evidence.read_claims(records))

    def dossiers(self, *records: DossierRecord) -> list:
        """Store the Dossiers in the tables that the importer fills."""
        with self.db.transaction() as connection:
            for record in records:
                key = f"{self.pilot} {record!r}"
                connection.execute(
                    "INSERT OR IGNORE INTO dossier_records VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (key, self.pilot, record.date, key, record.missions, record.status, record.rank,
                     None if record.medals is None else "\n".join(record.medals)),
                )
                for member in record.companions:
                    connection.execute(
                        "INSERT OR IGNORE INTO squad_members (id, pilotId, role) VALUES (?, ?, ?)",
                        (member.person, self.pilot, "observer" if member.observer else ""),
                    )
                    connection.execute(
                        "INSERT OR IGNORE INTO dossier_record_members "
                        "(recordId, wingmanId, rank, status, missions) VALUES (?, ?, ?, ?, ?)",
                        (key, member.person, member.rank, member.status, member.missions),
                    )
        return self.update()

    @property
    def ledger(self) -> list:
        return self.db.rpg_worlds.ledger(self.world.world_id)

    def value(self, state: str, owner: str = PILOT, person: str = "") -> int:
        [(value,)] = rows(
            self.db, "SELECT value FROM rpg_states WHERE worldId = ? AND owner = ? "
            "AND person = ? AND state = ?", self.world.world_id, owner, person, state,
        )
        return value


def rows(db: DatabaseManager, sql: str, *parameters) -> list[tuple]:
    with db.transaction() as connection:
        return [tuple(row) for row in connection.execute(sql, parameters)]


def contents(db: DatabaseManager, *tables: str, world: str = "") -> dict[str, list[tuple]]:
    """Every row, in an order that does not depend on when it was written."""
    result = {}
    for table in tables or TABLES:
        column = "id" if table == "rpg_worlds" else "worldId"
        found = rows(db, f"SELECT * FROM {table} WHERE ? IN ('', {column})", world)
        result[table] = sorted(found, key=repr)
    return result


@pytest.fixture
def db(tmp_path: Path) -> Iterator[DatabaseManager]:
    manager = DatabaseManager(str(tmp_path / "career.sqlite"))
    yield manager
    manager.close()


def catalogue_draw(key: str, count: int, highest: int) -> list[int]:
    """No simulated injury, and 50 in every dimension and value."""
    return [25 if count == 12 else highest] * count


def played(db: DatabaseManager, pilot: str = PILOT) -> StoredCareer:
    """The complete career of the evaluation catalogue."""
    career = StoredCareer(db, pilot, draw=catalogue_draw)
    names = ("A", "B") if pilot == PILOT else (f"{pilot} A", f"{pilot} B")
    career.dossiers(dossier(0, *(companion(name, missions=10) for name in names)))
    career.log(mission(1), mission(3, result="Shot Down"))
    career.claims(claim(1))
    career.log(mission(1), mission(3, result="Shot Down"), confirmation(1, 4))
    career.dossiers(dossier(
        10, companion(names[0], missions=12), companion(names[1], "Killed")
    ))
    return career


def test_the_stored_states_are_those_of_the_rules(db):
    career = played(db)
    assert [career.value(state) for state in ("fatigue", "morale", "stress")] == [0, 67, 15]
    assert (career.value("familiarity", "A", PILOT), career.value("regard", "A", PILOT)) == (32, 59)
    assert career.value("familiarity", "A", "B") == 20
    stored = db.rpg_worlds.find(PILOT)
    assert stored is not None
    assert (stored.world, stored.projected_at) == (career.world, day(10))
    assert rows(
        db, "SELECT kind, person, date, initial FROM rpg_memories WHERE owner = 'A' ORDER BY date"
    ) == [
        ("pilot shot down", PILOT, day(3), 60), ("claim confirmed", PILOT, day(4), 40),
        ("companion killed", "B", day(10), 90),
    ]


def test_values_and_names_are_stored_as_the_rules_give_them(db):
    career = StoredCareer(db)
    career.dossiers(dossier(0, *(companion(name) for name in "ABC")))
    found = companions(career.ledger)
    assert any(person.priority != person.credit for person in found.values())
    for name, person in found.items():
        assert (career.value("priority", name), career.value("credit", name)) == (
            person.priority, person.credit
        )


def test_the_ground_crew_take_no_name_in_use(db):
    names = crew_list("RFC").names
    career = StoredCareer(db)
    db.rpg_worlds.update(PILOT, lambda evidence: None, drawn_by_key, "import", names[2:])
    people = companions(career.ledger)
    assert {people[person].name for person in GROUND_CREW} == set(names[:2])


def test_an_update_takes_the_write_lock_before_it_reads(db):
    career = played(db)
    other = sqlite3.connect(db.db_path, timeout=0)

    def read(evidence: Evidence) -> None:
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("DELETE FROM rpg_events")

    try:
        career.update(read)
    finally:
        other.close()


def test_a_dossier_is_not_given_by_hand(db):
    career = played(db)
    before = contents(db)
    with pytest.raises(ValueError, match="dossier_records"):
        career.update(lambda evidence: evidence.add_dossier(dossier(12, companion("Z"))))
    assert contents(db) == before


@pytest.mark.parametrize("seed", range(4))
def test_the_database_gives_back_the_evidence_and_the_events(db, seed):
    """The same career in memory and in the database, reopened after each reading."""
    stored = StoredCareer(db)
    memory = Career(stored.world.world_id, nation="RFC")
    memory.draw, memory.encounters = drawn_by_key, True
    for method, records in random_career(seed):
        expected = getattr(memory, method)(*records)
        added = getattr(stored, method)(*records)
        # The first update of the database also begins the world.
        assert sorted(added, key=lambda event: event.event_id) == sorted(
            expected, key=lambda event: event.event_id
        )
    evidence = db.rpg_worlds.evidence(stored.world)
    for name in ("missions", "claims", "confirmations", "first_observed"):
        assert getattr(evidence, name) == getattr(memory.evidence, name)
    assert set(evidence.dossiers) == set(memory.evidence.dossiers)
    assert stored.ledger == memory.ledger
    everyone = sorted([PILOT, *companions(memory.ledger)])
    assert {
        (owner, person): value for owner, person, value in rows(
            db, "SELECT owner, person, value FROM rpg_states WHERE state = 'familiarity'"
        )
    } == {
        (one, other): familiarity(memory.ledger, one, other)
        for index, one in enumerate(everyone) for other in everyone[index + 1:]
    }


def test_ambiguous_and_partial_evidence_is_kept(db):
    career = StoredCareer(db)
    career.log(mission(1), mission(1, result="Shot Down"), mission(2, "", damaged=False, landed_home=True, took_off=0))
    career.claims(claim(2, False), claim(2, True), claim(2))
    evidence = db.rpg_worlds.evidence(career.world)
    assert [len(records) for records in evidence.missions.values()] == [2, 1]
    [partial] = evidence.missions[day(2), "", "nieuport 11"]
    assert (partial.damaged, partial.landed_home, partial.took_off) == (False, True, 0)
    [found] = evidence.claims.values()
    assert [item.confirmed for item in found] == [False, True, None]
    # A clear reading ends the doubt, and the second record leaves the table.
    career.log(mission(1))
    assert len(rows(db, "SELECT 1 FROM rpg_mission_records")) == 2


def test_evt_18_the_projections_are_deleted_and_rebuilt(db):
    career = played(db)
    before = contents(db)
    with db.transaction() as connection:
        for table in PROJECTIONS:
            connection.execute(f"DELETE FROM {table}")
    db.rpg_worlds.rebuild(PILOT)
    assert contents(db) == before
    with db.transaction() as connection:
        connection.execute("UPDATE rpg_states SET value = 1")
        connection.execute("DELETE FROM rpg_changes")
    # Not only an explicit rebuild: any update repairs them.
    assert career.update() == []
    assert contents(db) == before


def test_reading_the_same_files_again_writes_nothing(db):
    career = played(db)
    connection = db._get_conn()
    before = contents(db), connection.total_changes
    career.log(mission(1), mission(3, result="Shot Down"), confirmation(1, 4))
    career.claims(claim(1))
    assert (contents(db), connection.total_changes) == before


@pytest.mark.parametrize("table", [name for name in TABLES if name != "rpg_worlds"])
def test_evt_20_a_failure_saves_nothing(db, table):
    career = played(db)
    before = contents(db)
    with db.transaction() as connection:
        connection.execute(
            f"CREATE TEMP TRIGGER fail BEFORE INSERT ON {table} "
            "BEGIN SELECT RAISE(ABORT, 'injected failure'); END"
        )

    def read(evidence: Evidence) -> None:
        evidence.read_log([mission(12, result="Shot Down")], [confirmation(12, 13)])
        evidence.read_claims([claim(12, False)])
        evidence.flights[day(12), "10:00", "nieuport 11"] = FlightRecord("RFC-11", (("Cy Cole", False),))

    with pytest.raises(sqlite3.IntegrityError, match="injected failure"):
        career.update(read)
    assert contents(db) == before
    with db.transaction() as connection:
        connection.execute("DROP TRIGGER fail")
    assert career.update(read)
    assert contents(db) != before


def test_a_failure_of_the_import_takes_the_story_back_too(db):
    career = played(db)
    before = contents(db)
    with pytest.raises(RuntimeError, match="later step"), db.transaction():
        career.log(mission(12))
        raise RuntimeError("later step")
    assert contents(db) == before


def test_soc_64_the_story_is_calculated_again_from_the_evidence(db):
    chance = random.Random(5)

    def draw(key: str, count: int, highest: int) -> list[int]:
        return [chance.randint(0, highest) for _ in range(count)]

    career = StoredCareer(db, draw=draw)
    career.dossiers(dossier(0, companion("A")))
    career.log(mission(1, result="Crash Landed"))
    people = companions(career.ledger)
    before = contents(db)
    db.close()

    def no_draw(*_: object) -> list[int]:
        raise AssertionError("a stored draw was drawn again")

    reopened = DatabaseManager(str(db.db_path))
    try:
        assert reopened.rpg_worlds.update(PILOT, lambda evidence: None, no_draw, "later") == []
        reopened.rpg_worlds.rebuild(PILOT)
        assert contents(reopened) == before
        found = companions(reopened.rpg_worlds.ledger(career.world.world_id))
        assert found == people
        assert found[MECHANIC].name and found[MECHANIC].title == "Air Mechanic"
    finally:
        reopened.close()


def test_con_04_worlds_do_not_touch_each_other(db):
    first, second = played(db), played(db, "career-2")
    assert first.world.world_id != second.world.world_id
    before = contents(db, world=second.world.world_id)
    assert not {event.event_id for event in first.ledger} & {
        event.event_id for event in second.ledger
    }
    first.log(mission(12, result="Shot Down"))
    first.dossiers(dossier(20, companion("Z")))
    db.rpg_worlds.rebuild(PILOT)
    assert second.update() == []
    db.rpg_worlds.rebuild("career-2")
    assert contents(db, world=second.world.world_id) == before


def test_con_11_the_trace_of_the_morale(db):
    career = played(db)
    trace = rows(
        db, "SELECT change.date, change.rule, change.amount, change.rulesetVersion, "
        "event.eventType, event.effectiveAt FROM rpg_changes AS change "
        "LEFT JOIN rpg_events AS event ON event.id = change.eventId "
        "WHERE change.owner = ? AND change.state = 'morale' ORDER BY change.number", PILOT,
    )
    assert 75 + sum(amount for _, _, amount, *_ in trace) == career.value("morale")
    assert {rule for _, rule, *_ in trace} >= {
        "claim submitted", "shot down", "recovery", "claim confirmed", "companion killed",
    }
    for when, rule, _, ruleset, event_type, effective_at in trace:
        assert ruleset == RULESET_VERSION
        assert (event_type, effective_at) == ((None, None) if rule == "recovery" else (
            event_type, when
        ))
        assert rule == "recovery" or event_type


@pytest.mark.usefixtures("only_draws")
def test_con_13_newer_rules_wait_for_an_explicit_move(db, monkeypatch):
    career = played(db)
    before = contents(db)
    monkeypatch.setattr(rpg_world_module, "RULESET_VERSION", RULESET_VERSION + 1)
    monkeypatch.setitem(rpg_condition.EFFECTS, "mission flown", (30, 0, 0))

    assert career.log(mission(12)) == []
    after = contents(db)
    changed = {table for table in TABLES if after[table] != before[table]}
    assert changed == {"rpg_mission_records"}
    with pytest.raises(ValueError, match="other rules"):
        db.rpg_worlds.rebuild(PILOT)

    old = career.ledger
    added = db.rpg_worlds.adopt_ruleset(PILOT, catalogue_draw, "import")
    # What was flown meanwhile enters the story, and no old event changes.
    assert [event.event_type for event in added] == ["mission_flown"]
    assert career.ledger[:len(old)] == old
    # The flight of the same date, with the number of the new rules.
    assert career.value("fatigue") == 30
    stored = db.rpg_worlds.find(PILOT)
    assert stored is not None and stored.ruleset_version == RULESET_VERSION + 1
    assert db.rpg_worlds.adopt_ruleset(PILOT, catalogue_draw, "import") == []

    monkeypatch.setattr(rpg_world_module, "RULESET_VERSION", RULESET_VERSION)
    with pytest.raises(ValueError, match="newer rules"):
        db.rpg_worlds.adopt_ruleset(PILOT, catalogue_draw, "import")


def test_a_failed_move_keeps_the_old_rules(db, monkeypatch):
    played(db)
    before = contents(db)
    monkeypatch.setattr(rpg_world_module, "RULESET_VERSION", RULESET_VERSION + 1)
    monkeypatch.setitem(rpg_condition.EFFECTS, "mission flown", (30, 0, 0))

    def fail(*_: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    monkeypatch.setattr(rpg_world_module.RpgWorldRepository, "_save_projections", fail)
    with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
        db.rpg_worlds.adopt_ruleset(PILOT, catalogue_draw, "import")
    assert contents(db) == before


def test_a_career_has_one_world_and_only_when_asked(db):
    career = StoredCareer(db, begin=False)
    assert db.rpg_worlds.find(PILOT) is None
    for action in (career.update, lambda: db.rpg_worlds.rebuild(PILOT)):
        with pytest.raises(ValueError, match="no Campaign World"):
            action()
    world = db.rpg_worlds.create(PILOT, day(0), "", "now")
    with pytest.raises(ValueError, match="already has"):
        db.rpg_worlds.create(PILOT, day(3), "", "now")
    for wrong in ("unknown", "19160901", "1916-9-1"):
        with pytest.raises(ValueError):
            db.rpg_worlds.create("career-2", wrong, "", "now")
    stored = db.rpg_worlds.find(PILOT)
    assert stored is not None
    assert (stored.world, stored.projected_at) == (world, None)
    db.rpg_worlds.rebuild(PILOT)
    assert rows(db, "SELECT 1 FROM rpg_states") == []


# ── Migration ──


def _query(path: Path, sql: str) -> list[tuple]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


# The tables that each later schema adds to the older one.
_ADDED_SINCE = {
    "3.10": TABLES, "3.9": ("mission_plans", "mission_route_points", *TABLES),
}


def _old_database(path: Path, version: str) -> dict[str, list[tuple]]:
    """A database of an earlier schema with a career, and what its tables hold."""
    manager = DatabaseManager(str(path))
    career = StoredCareer(manager, begin=False)
    # The Dossier is stored, and only then the update finds no world.
    with pytest.raises(ValueError, match="no Campaign World"):
        career.dossiers(dossier(0, companion("A"), companion("B")))
    manager.close()
    connection = sqlite3.connect(path)
    try:
        for table in reversed(_ADDED_SINCE[version]):
            connection.execute(f"DROP TABLE {table}")
        connection.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (version,))
        connection.commit()
    finally:
        connection.close()
    return _tables(path)


def _tables(path: Path) -> dict[str, list[tuple]]:
    names = [name for (name,) in _query(
        path, "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )]
    return {name: _query(path, f"SELECT * FROM {name}") for name in names if name != "meta"}


def _backups(path: Path) -> list[Path]:
    return sorted((path.parent / ".woff-migration-backups").glob("*.backup.sqlite"))


@pytest.mark.parametrize("version", _ADDED_SINCE)
def test_an_earlier_database_gains_the_empty_tables(tmp_path, version):
    path = tmp_path / "carreira ação.sqlite"
    before = _old_database(path, version)
    manager = DatabaseManager(str(path))
    try:
        assert len(_backups(path)) == 1
        assert _tables(_backups(path)[0]) == before
        assert _tables(path) == {**before, **{table: [] for table in _ADDED_SINCE[version]}}
        assert rows(manager, "PRAGMA foreign_key_check") == []
        assert rows(manager, "PRAGMA integrity_check") == [("ok",)]
        # The Dossiers that were already stored are evidence of the new world.
        career = StoredCareer(manager)
        career.update()
        assert {"A", "B"} < set(companions(career.ledger))
        stored = contents(manager)
    finally:
        manager.close()
    reopened = DatabaseManager(str(path))
    try:
        assert contents(reopened) == stored
        assert rows(reopened, "PRAGMA foreign_key_check") == []
    finally:
        reopened.close()
    assert len(_backups(path)) == 1


@pytest.mark.parametrize("version", _ADDED_SINCE)
def test_a_failed_migration_leaves_the_database_as_it_was(tmp_path, monkeypatch, version):
    path = tmp_path / "career.sqlite"
    before = _old_database(path, version)

    def fail(*_: object) -> None:
        raise sqlite3.DatabaseError("injected failure")

    with monkeypatch.context() as patch:
        patch.setattr(DatabaseManager, "_validate_schema_contract", fail)
        with pytest.raises(sqlite3.DatabaseError, match="injected failure"):
            DatabaseManager(str(path))
    assert _tables(path) == before
    assert _query(path, "SELECT value FROM meta WHERE key = 'schema_version'") == [(version,)]


def test_an_application_that_supports_310_refuses_the_new_database(tmp_path, monkeypatch):
    path = tmp_path / "career.sqlite"
    DatabaseManager(str(path)).close()
    monkeypatch.setattr(database_module, "SCHEMA_VERSION", "3.10")
    with pytest.raises(database_module.UnsupportedSchemaVersion, match="future schema 3.23"):
        DatabaseManager(str(path))


@pytest.mark.parametrize("damage", [
    "ALTER TABLE rpg_events RENAME COLUMN eventKey TO otherKey",
    "ALTER TABLE rpg_memories DROP COLUMN initial",
])
def test_a_damaged_table_is_not_accepted(tmp_path, damage):
    path = tmp_path / "career.sqlite"
    DatabaseManager(str(path)).close()
    connection = sqlite3.connect(path)
    connection.execute(damage)
    connection.commit()
    connection.close()
    with pytest.raises(database_module.SchemaCompatibilityError, match="missing column rpg_"):
        DatabaseManager(str(path))
