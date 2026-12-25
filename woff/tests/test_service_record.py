"""The service record keeps every squadron of the career, and puts what happened under each."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..career_queries import CareerQueries
from ..career_views import ServicePosting, ServiceRecord
from ..database import DatabaseManager
from ..ui_contracts import PilotId
from .test_issue43_mission_victories import ClaimCampaign, campaign  # noqa: F401

ENLISTED = "Enlisted, based at Savy, rank: 2nd Lieutenant."
Line = tuple[object, ...]


def _line(day: int, event: str, squadron: str = "RFC-11", base: str = "Savy", clock: str = "8h;15") -> str:
    number = squadron.partition("-")[2]
    return f"{day}/;4/;1917;{clock};Flanders;{base};{squadron};Airco DH2;DH2;{event};{number} RFC\n"


def _import(played: ClaimCampaign, *lines: str) -> None:
    path = played.root / "Pilot1Squads.txt"
    path.write_text(f"{len(lines)}\n" + "".join(lines), encoding="cp1252")
    played.processor.process(str(path), "modified")


def _record(played: ClaimCampaign) -> ServiceRecord:
    [(owner,)] = played.rows("SELECT id FROM pilots")
    record = CareerQueries(lambda: sqlite3.connect(played.database_path)).service_record(PilotId(owner))
    assert record is not None
    return record


def _told(posting: ServicePosting) -> list[Line]:
    return [(entry.on.value.day if entry.on.value else None, entry.kind.value, entry.title, entry.detail)
            for entry in posting.entries]


def _days(posting: ServicePosting) -> tuple[int | None, int | None]:
    until = posting.until.value if posting.until is not None else None
    return posting.since.value.day if posting.since.value else None, until.day if until else None


TWO = (
    _line(1, ENLISTED, clock="0h;02"),
    _line(1, "New Personal Aircraft Allocated: Airco DH2"),
    _line(4, "Outdated Aircraft Withdrawn: Airco DH2 "),
    _line(6, "Transferred, based at Filescamp.", "RFC-60", "Filescamp"),
    _line(6, "New Personal Aircraft Allocated: Nieuport 17", "RFC-60", "Filescamp"),
)


def test_every_squadron_is_kept_with_its_time_and_aircraft(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5, 7)
    _import(campaign, *TWO)
    campaign.change("UPDATE pilots SET missions = 2, claimsCount = 0, killsCount = 0")
    record = _record(campaign)
    latest, first = record.postings
    assert (record.squadrons, record.since.value and record.since.value.day) == (2, 1)
    assert (first.squadron, _days(first), first.serving) == ("11 RFC", (1, 6), False)
    assert _told(first) == [(1, "Posting", "Enlisted as 2nd Lieutenant", "Savy, Flanders"),
                            (1, "Aircraft", "Airco DH2", "Your own machine")]
    assert (latest.squadron, _days(latest), latest.serving) == ("60 RFC", (6, None), True)
    assert latest.base.value == "Filescamp, Flanders"
    assert _told(latest) == [(6, "Posting", "Joined 60 RFC", "Transferred, based at Filescamp."),
                             (6, "Aircraft", "Nieuport 17", "Your own machine")]
    assert (first.missions.value, latest.missions.value) == (1, 1)
    assert (first.confirmed_victories.value, latest.confirmed_victories.value) == (0, 0)


def test_the_counts_of_two_squadrons_stay_unknown_while_a_flight_is_missing(
        campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5, 7)
    _import(campaign, *TWO)
    campaign.change("UPDATE pilots SET missions = 3, claimsCount = 0, killsCount = 1")
    assert [(posting.missions.value, posting.confirmed_victories.value)
            for posting in _record(campaign).postings] == [(None, None)] * 2


def test_a_flight_without_a_time_on_the_day_of_the_transfer_could_be_of_either(
        campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5, 6)
    _import(campaign, *TWO)
    campaign.change("UPDATE pilots SET missions = 2")
    assert [posting.missions.value for posting in _record(campaign).postings] == [1, 1]
    campaign.change("UPDATE missions SET time = '' WHERE date LIKE '%-06'")
    assert [posting.missions.value for posting in _record(campaign).postings] == [None, None]


STORED = "SELECT date, time, squadronName, event FROM service_records ORDER BY position"


def test_a_file_cut_short_leaves_nothing_behind(campaign: ClaimCampaign) -> None:  # noqa: F811
    _import(campaign, *TWO)
    whole = campaign.rows(STORED)
    assert len(whole) == 5
    path = campaign.root / "Pilot1Squads.txt"
    path.write_text("5\n" + "".join(TWO[:3]), encoding="cp1252")  # Fewer records than it states.
    campaign.processor.process(str(path), "modified")
    assert campaign.rows(STORED) == whole
    _import(campaign, *TWO[:4], TWO[4].removesuffix(" RFC\n"))  # Cut inside the last record.
    assert campaign.rows(STORED) != whole
    _import(campaign, *TWO)
    assert campaign.rows(STORED) == whole


def test_the_file_of_another_pilot_takes_the_place_of_the_first(campaign: ClaimCampaign) -> None:  # noqa: F811
    _import(campaign, *TWO)
    _import(campaign, _line(8, ENLISTED, "RFC-24", "Bertangles"))
    record = _record(campaign)
    assert (record.squadrons, [posting.squadron for posting in record.postings]) == (1, ["24 RFC"])


def test_a_file_of_another_enlistment_does_not_touch_the_career(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.change("UPDATE pilots SET enlisted = '1917-04-01'")
    _import(campaign, *TWO)
    whole = campaign.rows(STORED)
    assert len(whole) == 5
    _import(campaign, _line(8, ENLISTED, "RFC-24", "Bertangles"))  # The next pilot of the slot, before his Dossier.
    assert campaign.rows(STORED) == whole
    campaign.change("UPDATE pilots SET enlisted = '1917-04-08'")
    _import(campaign, *TWO)
    assert campaign.rows(STORED) == whole  # What was stored stays until the career's own file comes.
    _import(campaign, _line(8, ENLISTED, "RFC-24", "Bertangles"))
    assert [row[2] for row in campaign.rows(STORED)] == ["24 RFC"]


def test_a_return_to_a_squadron_is_a_new_posting_of_the_same_squadron(campaign: ClaimCampaign) -> None:  # noqa: F811
    _import(campaign, *TWO, _line(9, "New Personal Aircraft Allocated: Airco DH2"))
    record = _record(campaign)
    assert record.squadrons == 2
    assert [(posting.squadron, _days(posting)) for posting in record.postings] == [
        ("11 RFC", (9, None)), ("60 RFC", (6, 9)), ("11 RFC", (1, 6))]


def test_a_sentence_that_is_not_understood_is_shown_as_the_game_wrote_it(campaign: ClaimCampaign) -> None:  # noqa: F811
    _import(campaign, *TWO[:2], _line(3, "Granted leave."))
    assert _told(_record(campaign).postings[0])[-1] == (3, "Note", "Granted leave.", "")


def _state(played: ClaimCampaign, *ranks: tuple[str, str]) -> None:
    for number, (day, rank) in enumerate(ranks):
        played.change("INSERT INTO dossier_records (id, pilotId, campaign_date, content_digest, rank) "
                      f"SELECT 'r{number}', id, '1917-04-{day}', 'd{number}', '{rank}' FROM pilots")


def test_promotions_and_medals_stand_in_order_under_their_squadron(campaign: ClaimCampaign) -> None:  # noqa: F811
    _import(campaign, *TWO)
    campaign.change("DELETE FROM dossier_records")
    _state(campaign, ("03", "2nd Lieutenant"), ("08", "Lieutenant"), ("09", "Lieutenant"))
    campaign.change("INSERT INTO decorations (id, pilotId, name, date) SELECT 'm1', id, 'Fictional Cross', '1917-04-07' FROM pilots")
    campaign.change("INSERT INTO decorations (id, pilotId, name, date) SELECT 'm2', id, 'Fictional Star', '' FROM pilots")
    record = _record(campaign)
    assert _told(record.postings[0])[2:] == [
        (7, "Decoration", "Fictional Cross", ""), (8, "Promotion", "Lieutenant", "Before: 2nd Lieutenant")]
    assert len(_told(record.postings[1])) == 2
    assert (record.decorations, record.undated_decorations) == (2, ("Fictional Star",))


@pytest.mark.parametrize("result, title", [
    ("Shot Down — Died in Line of Duty", "Killed in action"), ("Died in Line of Duty", "Died in the line of duty")])
def test_nothing_of_the_service_follows_the_death_except_a_medal(
        campaign: ClaimCampaign, result: str, title: str) -> None:  # noqa: F811
    campaign.import_missions(5)
    _import(campaign, *TWO)  # The game moves the squadron on after the pilot died.
    campaign.change("DELETE FROM dossier_records")
    _state(campaign, ("03", "2nd Lieutenant"), ("08", "Lieutenant"))
    campaign.change("UPDATE pilots SET status = 'Deceased', missions = 1")
    campaign.change(f"UPDATE missions SET result = '{result}'")
    campaign.change("INSERT INTO decorations (id, pilotId, name, date) SELECT 'm1', id, 'Fictional Cross', '1917-04-09' FROM pilots")
    [posting] = _record(campaign).postings
    assert (posting.squadron, _days(posting), posting.serving, posting.missions.value) == ("11 RFC", (1, 5), False, 1)
    assert _told(posting)[2:] == [(5, "End of service", title, ""), (9, "Decoration", "Fictional Cross", "")]


def test_an_earlier_flight_of_the_day_does_not_tell_how_the_pilot_died(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    _import(campaign, *TWO[:2])
    campaign.change("INSERT INTO missions (id, pilotId, date, time, result) "
                    "SELECT 'late', id, '1917-04-05', '18:00', 'Died in Line of Duty' FROM pilots")
    campaign.change("UPDATE missions SET result = 'Shot Down' WHERE id <> 'late'")
    campaign.change("UPDATE pilots SET status = 'Deceased', missions = 2")
    assert _told(_record(campaign).postings[0])[-1] == (5, "End of service", "Died in the line of duty", "")


@pytest.mark.parametrize("status, serving", [
    ("Active", True), ("In Service", True), ("Leave", True), ("Wounded", True), ("Prisoner", False), ("PoW", False),
    ("Retired", False)])
def test_only_a_pilot_in_service_serves_to_this_day(
        campaign: ClaimCampaign, status: str, serving: bool) -> None:  # noqa: F811
    _import(campaign, *TWO[:2])
    campaign.change(f"UPDATE pilots SET status = '{status}'")
    assert _record(campaign).postings[0].serving is serving


def test_a_death_without_a_known_day_is_stated_without_one(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    _import(campaign, *TWO[:2])
    campaign.change("UPDATE pilots SET status = 'Deceased', missions = 4")
    [posting] = _record(campaign).postings
    assert (_days(posting), posting.serving) == ((1, None), False)
    assert _told(posting)[-1] == (None, "End of service", "Died", "")


def test_a_database_of_schema_312_gains_the_empty_table_and_is_filled_by_the_next_reading(tmp_path: Path) -> None:
    played = ClaimCampaign(tmp_path)
    try:
        _import(played, *TWO)
        played.database.close()
        with closing(sqlite3.connect(played.database_path)) as connection, connection:
            connection.execute("DROP TABLE service_records")
            connection.execute("UPDATE meta SET value = '3.12' WHERE key = 'schema_version'")
        assert _record(played).postings == ()  # Read before the migration.
        DatabaseManager(str(played.database_path)).close()
        assert _record(played).postings == ()
        played.open()
        _import(played, *TWO)
        assert len(_record(played).postings) == 2
    finally:
        played.database.close()
