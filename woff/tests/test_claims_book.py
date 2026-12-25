"""The claims book keeps the witness, the player's words, the enemy and the day of the answer."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..career_queries import CareerQueries
from ..career_views import ClaimsBook
from ..database import DatabaseManager
from ..normalization import normalize_victory_type, split_claim_text
from ..parsers.pilot_data_parser import WoFFPilotDataParser
from ..ui_contracts import PilotId
from .test_issue43_mission_victories import ClaimCampaign, campaign  # noqa: F401
from .test_live_ingestion_completeness import _log_record

ENEMY = "Albatros D.III"


def _claim(day: int, words: str = "He fell.", status: str = " Status : Confirmed ", witness: str = "Nobody",
           airman: str = "German Otto") -> str:
    return (f"{day}/;4/;1917;10h;30;Arras;Filescamp;OP;SE.5a;1;{ENEMY};{words} Witnessed by: {witness}{status};"
            f"40;SE5a;RFC-56;AlbDIII;albdiii_ac1,;;Jasta 11-A;{airman};Sample (HA)\n")


def _confirmation(day: int, answered: int, words: str = "He fell.") -> str:
    return f"{answered}/;4/;1917;5h;40;Confirmation Received of Claim submitted on: {_claim(day, words)}"


def _log(played: ClaimCampaign, *records: str) -> None:
    path = played.root / "Pilot1Log.txt"
    path.write_text(f"{len(records) + 1}\n" + _log_record(5, "Synthetic mission.") + "".join(records), encoding="cp1252")
    played.processor.process(str(path), "modified")


def _book(played: ClaimCampaign) -> ClaimsBook:
    [(owner,)] = played.rows("SELECT id FROM pilots")
    book = CareerQueries(lambda: sqlite3.connect(played.database_path)).claims_book(PilotId(owner))
    assert book is not None
    return book


def _days(played: ClaimCampaign) -> list[int | None]:
    return [claim.answered_on.value.day if claim.answered_on.value else None for claim in _book(played).claims]


@pytest.mark.parametrize("text, parts", [
    ("He fell. Witnessed by: Lt. Sample Status : Confirmed ", ("He fell.", "Lt. Sample")),
    ("He was witnessed by: many. Witnessed by: Nobody Status : Rejected", ("He was witnessed by: many.", "Nobody")),
    ("He fell. Witnessed by: Nobody", ("He fell.", "Nobody")),
    ("He fell. Status : Confirmed", ("He fell.", "")),
    ("Destroyed", ("Destroyed", "")),
    ("", ("", "")),
])
def test_the_game_ends_the_words_of_the_player_with_the_witness(text: str, parts: tuple[str, str]) -> None:
    assert split_claim_text(text) == parts


@pytest.mark.parametrize("words", ["He fell.", "He fell; I saw it; twice."])
def test_a_claim_tells_the_witness_from_the_enemy(tmp_path: Path, words: str) -> None:
    path = tmp_path / "Pilot1Claims.txt"
    path.write_text("1\n" + _claim(6, words, witness="Capt. Model"), encoding="cp1252")
    parser = WoFFPilotDataParser()
    assert parser.parse(str(path))
    [claim] = parser.victories
    assert claim.account == words
    assert (claim.witnesses, claim.enemyUnit, claim.enemyAirman, claim.confirmed) == (
        "Capt. Model", "Jasta 11-A", "German Otto Sample (HA)", True)


@pytest.mark.parametrize("log_first", [True, False])
def test_the_answer_has_its_day_in_either_import_order(campaign: ClaimCampaign, log_first: bool) -> None:  # noqa: F811
    steps = [lambda: _log(campaign, _confirmation(6, 9)),
             lambda: campaign.import_claims(_claim(6), _claim(7, status=" Status : Rejected "), _claim(8, status=""))]
    campaign.import_missions(5)
    for step in steps if log_first else reversed(steps):
        step()
    waiting, rejected, confirmed = _book(campaign).claims
    assert (waiting.confirmed, rejected.confirmed, confirmed.confirmed) == (None, False, True)
    assert _days(campaign) == [None, None, 9]
    assert (confirmed.witness.value, confirmed.account.value, confirmed.enemy_unit.value, confirmed.region.value) == (
        "Nobody", "He fell.", "Jasta 11-A", "Arras")


def test_claims_that_cannot_be_told_apart_have_a_day_only_when_it_is_the_same(
        campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(_claim(6, airman="German Otto"), _claim(6, airman="German Emil"))
    _log(campaign, _confirmation(6, 9))
    assert _days(campaign) == [None, None]  # Only one of the two answers is dated.
    _log(campaign, _confirmation(6, 9), _confirmation(6, 9))
    assert _days(campaign) == [9, 9]
    _log(campaign, _confirmation(6, 9), _confirmation(6, 11))
    assert _days(campaign) == [None, None]


def test_different_words_tell_two_claims_of_one_mission_apart(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(_claim(6, "The first fell."), _claim(6, "The second burned."))
    _log(campaign, _confirmation(6, 9, "The first fell."), _confirmation(6, 11, "The second burned."))
    book = _book(campaign)
    assert {claim.account.value: day for claim, day in zip(book.claims, _days(campaign))} == {
        "The first fell.": 9, "The second burned.": 11}


def test_reading_the_same_files_again_changes_nothing(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    for _ in range(2):
        campaign.import_claims(_claim(6))
        _log(campaign, _confirmation(6, 9))
        assert len(campaign.rows("SELECT 1 FROM claim_confirmations")) == 1
        assert len(_book(campaign).claims) == 1


def _as_schema_311(path: Path) -> None:
    """What earlier versions stored: the enemy as the witness, and the raw text as the type."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(
            "UPDATE victories SET victoryType = account || ' Witnessed by: ' || witnesses || ' Status : Confirmed', "
            "witnesses = enemyUnit || ' - ' || enemyAirman WHERE source_file = 'Pilot1Claims.txt'")
        for column in ("account", "enemyUnit", "enemyAirman"):
            connection.execute(f"ALTER TABLE victories DROP COLUMN {column}")
        connection.execute("DROP TABLE claim_confirmations")
        connection.execute("UPDATE meta SET value = '3.11' WHERE key = 'schema_version'")


def test_an_earlier_database_gets_its_witnesses_right_and_no_claim_twice(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(_claim(6))
    [(owner,)] = campaign.rows("SELECT id FROM pilots")
    campaign.change("INSERT INTO victories (id, pilotId, date, enemyType, witnesses, source_file) "
                    f"VALUES ('xml', '{owner}', '1917-04-02', 'Balloon', 'Lt. A - Lt. B', 'career.xml')")
    columns = ("SELECT source_file, witnesses, account, enemyUnit, enemyAirman, victoryType FROM victories "
               "ORDER BY source_file")
    before = campaign.rows(columns)
    campaign.database.close()
    path = Path(campaign.database_path)
    _as_schema_311(path)
    DatabaseManager(str(path)).close()
    after = campaign.rows(columns)
    assert after[0] == before[0] == (
        "Pilot1Claims.txt", "Nobody", "He fell.", "Jasta 11-A", "German Otto Sample (HA)", before[0][5])
    assert after[1][1] == "Lt. A - Lt. B"
    campaign.import_claims(_claim(6))
    assert len(campaign.rows("SELECT 1 FROM victories")) == 2


def test_a_database_not_migrated_yet_still_opens_the_book(campaign: ClaimCampaign) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(_claim(6))
    campaign.database.close()
    _as_schema_311(Path(campaign.database_path))
    [claim] = _book(campaign).claims
    assert claim.confirmed is True and claim.enemy_unit.value is None and claim.answered_on.value is None
    assert claim.witness.value is None  # That database holds the enemy there.


@pytest.mark.parametrize("told, held, expected", [
    ("He fell", "- Jasta 11-A German Otto", ("", "", "Jasta 11-A German Otto")),  # Cut at a semicolon.
    ("Destroyed — In Flames", "Jasta 11-A - German Otto Sample (HA)", ("", "Jasta 11-A", "German Otto Sample (HA)")),
    ("He fell. Witnessed by: Nobody", "Jasta 11-A -", ("Nobody", "Jasta 11-A", "")),
    ("He fell. Witnessed by: Nobody", "-", ("Nobody", "", "")),
])
def test_the_migration_loses_nothing_of_the_enemy(
        campaign: ClaimCampaign, told: str, held: str, expected: tuple[str, str, str]) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(_claim(6))
    campaign.database.close()
    path = Path(campaign.database_path)
    _as_schema_311(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE victories SET victoryType = ?, witnesses = ?", (told, held))
    DatabaseManager(str(path)).close()
    assert campaign.rows("SELECT witnesses, enemyUnit, enemyAirman FROM victories") == [expected]


def _former_witnesses(record: str) -> str:
    """What versions before schema 3.12 stored as the witness, from fixed places in the record."""
    fields = [field.strip() for field in record.split(";")]
    return f"{fields[18]} - {fields[19]} {fields[20]}".strip()


_RECORDS = [
    _claim(6), _claim(6, "He fell; twice."), _claim(6, "He fell; a; b."), _claim(6, "In flames; a; b; c."),
    _claim(6, "In flames; a; b; c; d; e; f."), _claim(6, "I wrote Status : Rejected; yes."),
    _claim(6, "In flames."), _claim(6, "Seen; witnessed by: many; yes."), _claim(6, "In flames, confirmed; a; b; c."),
    _claim(6, "In flames; x", witness=""), _claim(6).replace("Jasta 11-A", ""), _claim(6).replace("German Otto", ""),
]


@pytest.mark.parametrize("source", ["Pilot1Claims.txt", "career.xml"])
@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("record", _RECORDS)
def test_a_claim_of_an_earlier_version_is_corrected_and_never_stored_twice(
        campaign: ClaimCampaign, record: str, known: bool, source: str) -> None:  # noqa: F811
    campaign.import_missions(5)
    campaign.import_claims(record)
    columns = "SELECT witnesses, IFNULL(enemyUnit, ''), enemyAirman, confirmed, account FROM victories"
    expected = campaign.rows(columns)
    assert expected[0][0] in ("Nobody", "")
    campaign.database.close()
    path = Path(campaign.database_path)
    _as_schema_311(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE victories SET victoryType = ?, confirmed = NULL, witnesses = ?, source_file = ?",
                           (normalize_victory_type(record.split(";")[11]), _former_witnesses(record), source))
        if not known:
            connection.execute("DELETE FROM victory_source_records")
    campaign.open()
    campaign.import_claims(record)
    assert campaign.rows(columns) == expected


def test_a_record_cut_before_the_name_gives_no_airman(tmp_path: Path) -> None:
    path = tmp_path / "Pilot1Claims.txt"
    path.write_text("1\n" + _claim(6).split("Sample")[0], encoding="cp1252")
    parser = WoFFPilotDataParser()
    parser.parse(str(path))
    assert [claim.enemyAirman for claim in parser.victories] == [""]


@pytest.mark.parametrize("known", [True, False])
@pytest.mark.parametrize("words", ["He fell.", "In flames."])
def test_two_claims_of_one_minute_stay_two_after_the_migration(
        campaign: ClaimCampaign, words: str, known: bool) -> None:  # noqa: F811
    records = _claim(6, words), _claim(6, words, airman="German Emil")
    campaign.import_missions(5)
    campaign.import_claims(*records)
    columns = "SELECT witnesses, enemyUnit, enemyAirman, confirmed, account FROM victories ORDER BY enemyAirman"
    expected = campaign.rows(columns)
    assert len(expected) == 2
    campaign.database.close()
    path = Path(campaign.database_path)
    _as_schema_311(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE victories SET victoryType = ?",
                           (normalize_victory_type(records[0].split(";")[11]),))
        if not known:
            connection.execute("DELETE FROM victory_source_records")
    campaign.open()
    campaign.import_claims(*records)
    assert campaign.rows(columns) == expected
