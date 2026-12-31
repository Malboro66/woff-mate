"""A new pilot with the name and slot of the last one never inherits that career (#87)."""
from __future__ import annotations

from pathlib import Path

import pytest

from ..ingestion.outcome import ProcessingStatus
from ..ingestion.snapshot import SnapshotFailure, SnapshotFailureKind
from .test_dossier_parser import _encode_dossier
from .test_pilot_vacancy import _dossier_fixture, runtime  # noqa: F401

OLD, NEW = "0h;02", "11h;47"
MISSIONS = 46  # The line of the Dossier that counts the missions flown.


class Slot:
    """The three files of pilot slot 1, written the way the game writes them."""

    def __init__(self, root: Path, handler, database) -> None:
        self.root, self.handler, self.database = root, handler, database

    def dossier(self, missions: int, enlisted: int = 6, rank: str = "", skill: str = "") -> Path:
        lines = _dossier_fixture("current_full_sanitized.txt")
        lines[12:15] = [str(enlisted), "4", "1917"]
        lines[6:9] = [str(7 + missions), "4", "1917"]  # The day that the campaign has reached.
        lines[MISSIONS] = str(missions)
        lines[3], lines[41] = rank or lines[3], skill or lines[41]
        path = self.root / "Pilot1Dossier.txt"
        path.write_bytes(_encode_dossier(lines, path.name))
        return path

    def squads(self, clock: str, day: int = 6, records: int = 1) -> Path:
        path = self.root / "Pilot1Squads.txt"
        rows = [f"{day}/;4/;1917;{clock};Flanders;Savy;RFC-11;Airco DH2;DH2;"
                "Enlisted, based at Savy, rank: 2nd Lieutenant.;11 RFC\n",
                f"{day + 1}/;4/;1917;8h;15;Flanders;Savy;RFC-11;Airco DH2;DH2;"
                "New Personal Aircraft Allocated: Airco DH2;11 RFC\n"][:records]
        path.write_text(f"{len(rows)}\n" + "".join(rows), encoding="cp1252")
        return path

    def log(self, day: int) -> Path:
        path = self.root / "Pilot1Log.txt"
        path.write_text(f"1\n{day};4;1917;10;30;Arras;A Field;OP;SE.5a;;45;100;"
                        "SE.5a;A Squadron;troops;Target;N50;E2;;Synthetic mission.\n", encoding="ascii")
        return path

    def read(self, *paths: Path) -> list[ProcessingStatus]:
        return [self.handler.processor.process(str(path), "modified").status for path in paths]

    def rows(self, sql: str) -> list[tuple]:
        return [tuple(row) for row in self.database._get_conn().execute(sql).fetchall()]

    def careers(self) -> list[tuple]:
        """Each career by age: its missions, and the time of its enlistment."""
        return self.rows(
            "SELECT (SELECT group_concat(substr(date, -2)) FROM missions WHERE pilotId = p.id), "
            "(SELECT time FROM service_records WHERE pilotId = p.id AND position = 0) "
            "FROM pilots AS p ORDER BY p.rowid")




@pytest.fixture
def slot(runtime):  # noqa: F811
    root, _config, database, handler = runtime
    played = Slot(root, handler, database)
    played.read(played.dossier(1), played.log(8), played.squads(OLD))
    assert [missions for missions, _time in played.careers()] == ["08"]
    return played


def test_a_replacement_made_while_the_app_was_closed_is_another_career(slot: Slot) -> None:
    [(old,)] = slot.rows("SELECT id FROM pilots")
    squads, log, dossier = slot.squads(NEW), slot.log(9), slot.dossier(2)
    slot.read(dossier, log, squads)
    assert [missions for missions, _time in slot.careers()] == ["08", "09"]
    assert len({time for _missions, time in slot.careers()}) == 2
    [(bound,)] = slot.rows("SELECT pilotId FROM pilot_slot_bindings")
    assert bound != old
    members = slot.rows("SELECT pilotId, COUNT(*) FROM squad_members GROUP BY pilotId")
    assert len(members) == 2 and members[0][1] == members[1][1]


def test_the_next_flight_of_the_same_pilot_stays_in_the_career(slot: Slot) -> None:
    squads, log, dossier = slot.squads(OLD, records=2), slot.log(9), slot.dossier(2)
    slot.read(dossier, log, squads)
    assert [missions for missions, _time in slot.careers()] == ["08,09"]


def test_the_new_career_goes_on_as_one(slot: Slot) -> None:
    for day, count in ((9, 2), (10, 3), (11, 4)):
        squads, log, dossier = slot.squads(NEW), slot.log(day), slot.dossier(count)
        slot.read(dossier, log, squads, dossier)
    assert [missions for missions, _time in slot.careers()] == ["08", "09,10,11"]


def test_files_of_the_new_pilot_wait_for_the_dossier(slot: Slot) -> None:
    before = slot.careers()
    paths = [slot.squads(NEW), slot.log(9)]
    assert slot.read(*paths) == [ProcessingStatus.DEPENDENCY_PENDING] * 2
    assert slot.careers() == before
    slot.read(slot.dossier(2), *paths)
    assert [missions for missions, _time in slot.careers()] == ["08", "09"]


def test_a_squads_file_of_another_enlistment_day_proves_nothing(slot: Slot) -> None:
    slot.squads(NEW, day=7)
    slot.read(slot.dossier(2))
    assert len(slot.careers()) == 1


def test_without_a_readable_squads_file_the_career_goes_on(slot: Slot) -> None:
    (slot.root / "Pilot1Squads.txt").unlink()
    slot.read(slot.dossier(2))
    slot.squads(NEW).write_text("2\n", encoding="cp1252")
    slot.read(slot.dossier(3))
    assert len(slot.careers()) == 1


def test_a_career_without_a_stored_enlistment_goes_on(slot: Slot) -> None:
    connection = slot.database._get_conn()
    connection.execute("DELETE FROM service_records")
    connection.commit()
    slot.squads(NEW)
    slot.read(slot.dossier(2))
    assert len(slot.careers()) == 1


def test_an_unchanged_dossier_never_starts_a_career(slot: Slot) -> None:
    slot.squads(NEW)
    slot.read(slot.root / "Pilot1Dossier.txt")
    assert len(slot.careers()) == 1


def test_files_of_a_pilot_of_another_day_wait_too(slot: Slot) -> None:
    before = slot.rows("SELECT * FROM pilots"), slot.careers()
    paths = [slot.squads(NEW, day=7), slot.log(9)]
    assert slot.read(*paths) == [ProcessingStatus.DEPENDENCY_PENDING] * 2
    assert (slot.rows("SELECT * FROM pilots"), slot.careers()) == before
    slot.read(slot.dossier(2, enlisted=7), *paths)
    assert [missions for missions, _time in slot.careers()] == ["08", "09"]


def test_a_career_joined_by_an_earlier_version_still_takes_its_files(slot: Slot) -> None:
    connection = slot.database._get_conn()
    connection.execute("UPDATE pilots SET enlisted = '1917-04-07'")
    connection.commit()
    assert slot.read(slot.squads(NEW, day=7), slot.log(9)) == [ProcessingStatus.SUCCESS] * 2
    assert slot.careers() == [("08,09", "11:47")]


def test_a_file_that_waited_never_enters_the_career_of_yet_another_pilot(slot: Slot) -> None:
    processor = slot.handler.processor
    waiting = processor.process(str(slot.squads(NEW)), "modified")
    squads = slot.squads("15h;20")
    slot.read(slot.dossier(2))
    assert processor.replay_dependency(waiting, "modified").status is ProcessingStatus.PERMANENT_REJECTION
    slot.read(squads)
    assert [time for _missions, time in slot.careers()] == ["00:02", "15:20"]


def test_a_locked_squads_file_is_tried_again(slot: Slot, monkeypatch: pytest.MonkeyPatch) -> None:
    squads, dossier = slot.squads(NEW), slot.dossier(2)
    guard, locked = slot.handler.processor.guard, [True, True]
    acquire = guard.acquire

    def busy(path):
        if str(path).endswith("Squads.txt") and locked:
            locked.pop()
            raise SnapshotFailure(SnapshotFailureKind.INACCESSIBLE, 1)
        return acquire(path)

    monkeypatch.setattr(guard, "acquire", busy)
    assert slot.read(dossier, squads) == [ProcessingStatus.SUCCESS] * 2
    assert len(slot.careers()) == 2


def test_a_missing_squads_file_costs_no_wait(slot: Slot, monkeypatch: pytest.MonkeyPatch) -> None:
    (slot.root / "Pilot1Squads.txt").unlink()
    asked: list[str] = []
    acquire = slot.handler.processor.guard.acquire
    monkeypatch.setattr(slot.handler.processor.guard, "acquire",
                        lambda path: (asked.append(str(path)), acquire(path))[1])
    slot.read(slot.log(9))
    assert not [path for path in asked if path.endswith("Squads.txt")]


@pytest.mark.parametrize("empty", [True, False])
def test_a_squads_file_that_stays_unreadable_stops_no_import(
        slot: Slot, monkeypatch: pytest.MonkeyPatch, empty: bool) -> None:
    squads = slot.squads(NEW)
    guard = slot.handler.processor.guard
    acquire = guard.acquire
    if empty:
        squads.write_bytes(b"")

    def locked(path):
        if not empty and str(path).endswith("Squads.txt"):
            raise SnapshotFailure(SnapshotFailureKind.INACCESSIBLE, 1)
        return acquire(path)

    monkeypatch.setattr(guard, "acquire", locked)
    assert slot.read(slot.dossier(2), slot.log(9)) == [ProcessingStatus.SUCCESS] * 2
    assert not slot.handler._startup_inventory_rejected
    assert len(slot.careers()) == 1
