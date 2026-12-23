"""The simulator's squadron record: exact squadron, exact day, and nothing guessed."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from career_database_support import career_database, change
from squadron_files_support import ace_file, period, squadron_file
import woff_desktop
from woff.career_queries import CareerQueries
from woff.p0_desktop.formatting import squadron_period_cards
from woff.squadron_history import SquadronHistory, find_campaign_data
from woff.ui_contracts import PilotId
from woff_query import connect_db

FIRST = period(("01", "03", "1917"), ("31", "03", "1917"), base="Oak Field")
SECOND = period(("01", "04", "1917"), ("02", "04", "1917"))
IN_MARCH, IN_APRIL = date(1917, 3, 31), date(1917, 4, 1)


@pytest.fixture
def game(tmp_path: Path) -> Path:
    squadron_file(tmp_path, "Cedar 9.txt", [FIRST, SECOND])
    ace_file(tmp_path)
    return tmp_path


def test_the_period_of_the_day_is_read_with_the_names_of_its_pilots(game: Path) -> None:
    history = SquadronHistory(game)
    march, april = history.period("Cedar 9", IN_MARCH), history.period("cedar 9", IN_APRIL)
    assert march is not None and april is not None
    assert (march.base, april.base) == ("Oak Field", "Cedar Field")
    assert april.aircraft == ("Scout A", "Scout B")
    assert (april.pilots, april.unnamed_pilots) == (("Fictional Alder",), 1)
    assert history.period("Cedar 9", date(1917, 4, 3)) is None


def test_a_file_with_another_name_needs_the_same_number_and_squadron(tmp_path: Path) -> None:
    squadron_file(tmp_path, "RFC-9.txt", [SECOND])
    squadron_file(tmp_path, "Other 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                                   base="Wrong Field", short="Other 9")])
    found = SquadronHistory(tmp_path).period("Cedar 9", IN_APRIL)
    assert found is not None and found.base == "Cedar Field"
    assert SquadronHistory(tmp_path).period("Cedar 19", IN_APRIL) is None


def test_a_file_that_states_another_squadron_is_not_used(tmp_path: Path) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                                   short="Birch 9")])
    assert SquadronHistory(tmp_path).period("Cedar 9", IN_APRIL) is None


@pytest.mark.parametrize("data", [b"", b"plain text\n", b"\x80\x81\n"])
def test_an_unsupported_file_gives_no_period(game: Path, data: bytes) -> None:
    (game / "Squadrons" / "Cedar 9.txt").write_bytes(data)
    assert SquadronHistory(game).period("Cedar 9", IN_APRIL) is None


def test_a_truncated_file_gives_no_period(tmp_path: Path) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [FIRST, SECOND], count="3")
    assert SquadronHistory(tmp_path).period("Cedar 9", IN_APRIL) is None


def test_missing_names_never_hide_the_squadron(game: Path) -> None:
    (game / "TestlandAces.txt").unlink()
    found = SquadronHistory(game).period("Cedar 9", IN_APRIL)
    assert found is not None and (found.pilots, found.unnamed_pilots) == ((), 2)
    assert squadron_period_cards(found)[1][1] == [
        "2 listed pilots have no name in the simulator's files."]


def test_the_nation_in_a_file_cannot_point_outside_the_folder(tmp_path: Path) -> None:
    game = tmp_path / "game"
    game.mkdir()
    ace_file(tmp_path)
    squadron_file(game, "Cedar 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                               nation="../Testland")])
    found = SquadronHistory(game).period("Cedar 9", IN_APRIL)
    assert found is not None and found.pilots == ()


def test_the_folder_is_found_at_or_beside_a_watched_one(game: Path, tmp_path: Path) -> None:
    (game / "Pilots").mkdir()
    assert find_campaign_data([str(game / "Pilots")]) == game
    assert find_campaign_data([str(game)]) == game
    assert find_campaign_data([str(game / "Pilots" / "deeper")]) is None


def test_a_dead_pilot_is_seen_on_the_last_flight_and_others_today(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries, owner = CareerQueries(lambda: connect_db(str(path))), PilotId("career-aster-1")
    change(path, "UPDATE pilots SET startDate = '1917-04-20'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 20))
    change(path, "UPDATE pilots SET status = 'Deceased'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 3))
    change(path, "UPDATE pilots SET startDate = NULL, status = 'Active'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 3))
    assert queries.squadron_day(PilotId("career-aster-2")) is None


def test_the_command_joins_the_career_with_the_game_files(game: Path, tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET squadron = 'Cedar 9', startDate = '1917-04-02'")
    queries = CareerQueries(lambda: connect_db(str(path)))
    owner = PilotId("career-aster-1")
    shown = woff_desktop.DatabasePresentation(queries, SquadronHistory(game)).squadron_period(owner)
    assert shown is not None and shown.base == "Cedar Field"
    assert woff_desktop.DatabasePresentation(queries).squadron_period(owner) is None


def test_a_wrong_game_folder_is_explained(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = career_database(tmp_path)
    missing = tmp_path / "absent"
    assert woff_desktop.main(["--db", str(path), "--game-data", str(missing)]) == 2
    assert "No Squadrons folder" in capsys.readouterr().err
