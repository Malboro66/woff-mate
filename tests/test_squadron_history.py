"""The simulator's squadron record: exact squadron, exact day, and nothing guessed."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from career_database_support import career_database, change
from squadron_files_support import (
    ace_file,
    ace_record,
    period,
    picture_file,
    rank_file,
    squadron_file,
    victory_file,
)

import woff_desktop
from woff.ace_medals import AceMedal
from woff.career_queries import CareerQueries, _last_squadron
from woff.career_views import CareerMember, HistoricalPilot, SquadronGap, SquadronPeriod
from woff.p0_desktop.formatting import squadron_history_card, squadron_roster
from woff.squadron_history import SquadronHistory, _victory_days, find_campaign_data
from woff.ui_contracts import FieldValue, PilotId, UnavailableReason
from woff_query import connect_db

FIRST = period(("01", "03", "1917"), ("31", "03", "1917"), base="Oak Field")
SECOND = period(("01", "04", "1917"), ("02", "04", "1917"))
IN_MARCH, IN_APRIL = date(1917, 3, 31), date(1917, 4, 1)


@pytest.fixture
def game(tmp_path: Path) -> Path:
    squadron_file(tmp_path, "Cedar 9.txt", [FIRST, SECOND])
    ace_file(tmp_path)
    return tmp_path


def _alder(victories: int | None) -> HistoricalPilot:
    return HistoricalPilot("TestAce1", "Fictional Alder", "Lieutenant", victories, None, ())


def _found(history: SquadronHistory, squadron: str = "Cedar 9", on: date = IN_APRIL) -> SquadronPeriod:
    period_shown = history.period(squadron, on)
    assert isinstance(period_shown, SquadronPeriod), period_shown
    return period_shown


def test_the_period_of_the_day_is_read_with_the_names_of_its_pilots(game: Path) -> None:
    history = SquadronHistory(game)
    march, april = _found(history, on=IN_MARCH), _found(history, "cedar 9")
    assert (march.base, april.base) == ("Oak Field", "Cedar Field")
    assert april.aircraft == ("Scout A", "Scout B")
    assert (april.pilots, april.unnamed_pilots) == ((_alder(2),), 1)
    assert march.pilots == (_alder(1),)
    assert history.period("Cedar 9", date(1917, 4, 3)) is SquadronGap.NO_PERIOD


def test_a_file_with_another_name_needs_the_same_number_and_squadron(tmp_path: Path) -> None:
    squadron_file(tmp_path, "RFC-9.txt", [SECOND])
    squadron_file(tmp_path, "Other 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                                   base="Wrong Field", short="Other 9")])
    assert _found(SquadronHistory(tmp_path)).base == "Cedar Field"
    assert SquadronHistory(tmp_path).period("Cedar 19", IN_APRIL) is SquadronGap.NO_PERIOD


@pytest.mark.parametrize(("squadron", "stated"), [
    ("RFC-11", "11 RFC"), ("Esc 57", "Esc N 57"), ("Esc IX", "9me Escadrille"), ("94th", "94th Aero USAS")])
def test_the_game_knows_a_squadron_by_the_name_of_its_file(tmp_path: Path, squadron: str, stated: str) -> None:
    squadron_file(tmp_path, f"{squadron}.txt", [period(("01", "04", "1917"), ("02", "04", "1917"), short=stated)])
    assert _found(SquadronHistory(tmp_path), squadron).name == f"{stated} in full"
    assert SquadronHistory(tmp_path).period(f"Other {squadron}", IN_APRIL) is SquadronGap.NO_PERIOD


@pytest.mark.parametrize(("dossier", "stated"), [
    ("Escadrille N 112", "Esc N 112"), ("Esc BR 210", "Escadrille BR 210 ")])
def test_escadrille_and_its_short_form_name_one_squadron(tmp_path: Path, dossier: str, stated: str) -> None:
    record = period(("01", "04", "1917"), ("02", "04", "1917"), short=stated)
    squadron_file(tmp_path, f"Esc {dossier.split()[-1]}.txt", [record])
    assert isinstance(SquadronHistory(tmp_path).period(dossier, IN_APRIL), SquadronPeriod)
    assert SquadronHistory(tmp_path).period(dossier.replace(" N", " SPA").replace(" BR", " C"), IN_APRIL
                                            ) is SquadronGap.NO_PERIOD


@pytest.mark.parametrize(("file", "dossier", "flown"), [
    ("RFC-11", "11 RFC", ""), ("Esc 57", "Esc N 57 GC 11", ""), ("Esc 57", "Esc N 57  GC 11 ", "Esc 57"),
    ("Esc IX", "9me Escadrille", "Esc IX"), ("RNAS-3", "203 RAF", "RNAS-3")])
def test_the_name_in_the_dossier_leads_to_the_same_file(
        tmp_path: Path, file: str, dossier: str, flown: str) -> None:
    day = ("01", "04", "1917"), ("02", "04", "1917")
    squadron_file(tmp_path, f"{file}.txt", [period(*day, short=dossier)])
    found = SquadronHistory(tmp_path).period(dossier, IN_APRIL, flown)
    assert isinstance(found, SquadronPeriod) and found.name == " ".join(f"{dossier} in full".split(" "))
    # After a transfer the file of the last flight states another squadron.
    assert SquadronHistory(tmp_path).period("Birch Flight", IN_APRIL, file) is SquadronGap.NO_PERIOD


def test_the_last_flight_tells_which_of_two_squadrons_with_one_name(tmp_path: Path) -> None:
    for name in ("Esc II", "Esc III"):
        squadron_file(tmp_path, f"{name}.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                                       short="2me Escadrille", base=f"{name} Field")])
    found = SquadronHistory(tmp_path).period("2me Escadrille", IN_APRIL, "Esc III")
    assert isinstance(found, SquadronPeriod) and found.base == "Esc III Field"


@pytest.mark.parametrize(("flights", "expected"), [
    ([("1917-04-03", "9:30", "Esc II"), ("1917-04-03", "10:30", "Esc III")], ("1917-04-03", "10:30", "Esc III")),
    ([("1917-04-03", "10:30", "Esc II"), ("1917-04-03", "9:30", "Esc III")], ("1917-04-03", "10:30", "Esc II")),
    ([("1917-04-03", "", "Esc II"), ("1917-04-03", "10:30", "Esc III")], ("1917-04-03", "24:00", "")),
    ([("1917-04-03", None, "Esc II"), ("1917-04-03", "bad", "Esc III")], ("1917-04-03", "24:00", "")),
    ([("1917-04-03", "10:30", "Esc II"), ("1917-04-03", "10:30", "Esc III")], ("1917-04-03", "10:30", "")),
    ([("1917-04-03", "", "Esc II"), ("1917-04-03", "", "Esc II")], ("1917-04-03", "24:00", "Esc II")),
    ([("1917-04-03", "10:30", "Esc II"), ("1917-04-04", "10:30", "")], ("1917-04-03", "10:30", "Esc II")),
    ([("", "10:30", "Esc II")], ("", "24:00", "")), ([], ("", "24:00", ""))])
def test_the_squadron_of_the_last_flight_is_never_guessed(
        flights: list[tuple[str, str | None, str]], expected: tuple[str, str, str]) -> None:
    rows: Any = [dict(zip(("date", "time", "squadron"), flight)) for flight in flights]
    assert _last_squadron(rows) == expected


@pytest.mark.parametrize(("nation", "file"), [("America", "USA"), ("Belgian", "Belgium"), ("France", "France")])
def test_the_pilots_of_every_nation_are_named(tmp_path: Path, nation: str, file: str) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"), nation=nation)])
    ace_file(tmp_path)
    (tmp_path / "TestlandAces.txt").rename(tmp_path / f"{file}Aces.txt")
    assert [pilot.name for pilot in _found(SquadronHistory(tmp_path)).pilots] == ["Fictional Alder"]


@pytest.mark.parametrize(("squadron", "stated", "installed"), [
    ("Esc 31", "Escadrille MS 31", "N 31.bmp"), ("Esc 31", "Esc N 31 GC 12", "N 31.bmp"),
    ("Esc 31", "Esc SPA 31 GC 12", "SPA 31.bmp"), ("94th", "94th Aero USAS", "94th Aero.bmp"),
    ("Esc 31", "Esc SOP 31", "SOP 31.bmp"), ("Esc 31", "Esc C 31", None), ("Esc 31", "Esc N 311", None)])
def test_an_emblem_installed_under_another_name_is_found(
        tmp_path: Path, squadron: str, stated: str, installed: str | None) -> None:
    squadron_file(tmp_path, f"{squadron}.txt", [period(("01", "04", "1917"), ("02", "04", "1917"), short=stated)])
    pictures = {name: picture_file(tmp_path, f"Squadrons/{name}", width=width)
                for width, name in enumerate(("N 31.bmp", "SPA 31.bmp", "SOP 31.bmp", "94th Aero.bmp"), 8)}
    assert _found(SquadronHistory(tmp_path), squadron).emblem == (pictures[installed] if installed else None)


@pytest.mark.parametrize("data", [b"", b"plain text\n", b"\x80\x81\n",
                                  b"12345678901234\x80\n"])
def test_an_unsupported_file_gives_no_period(game: Path, data: bytes) -> None:
    (game / "Squadrons" / "Cedar 9.txt").write_bytes(data)
    assert SquadronHistory(game).period("Cedar 9", IN_APRIL) is SquadronGap.UNREADABLE


def test_a_date_with_impossible_length_is_not_converted(tmp_path: Path) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [period(("0" * 20 + "1", "04", "1917"), ("02", "04", "1917"))])
    assert not isinstance(SquadronHistory(tmp_path).period("Cedar 9", IN_APRIL), SquadronPeriod)


@pytest.mark.parametrize("count", ["3", "9999999999", "0" * 20 + "2"])
def test_a_file_with_an_impossible_count_gives_no_period(tmp_path: Path, count: str) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [FIRST, SECOND], count=count)
    assert SquadronHistory(tmp_path).period("Cedar 9", IN_APRIL) is SquadronGap.UNREADABLE


def test_missing_names_never_hide_the_squadron(game: Path) -> None:
    (game / "TestlandAces.txt").unlink()
    found = _found(SquadronHistory(game))
    assert (found.pilots, found.unnamed_pilots) == ((), 2)
    assert squadron_roster((), found) == ([], ["2 more listed pilots could not be named."])


def test_the_nation_in_a_file_cannot_point_outside_the_folder(tmp_path: Path) -> None:
    game = tmp_path / "game"
    game.mkdir()
    ace_file(tmp_path)
    squadron_file(game, "Cedar 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                               nation="../Testland")])
    found = _found(SquadronHistory(game))
    assert found.pilots == ()


def test_the_folder_is_found_at_or_beside_a_watched_one(game: Path, tmp_path: Path) -> None:
    (game / "Pilots").mkdir()
    assert find_campaign_data([str(game / "Pilots")]) == game
    assert find_campaign_data([str(game)]) == game
    assert find_campaign_data([str(game / "Pilots" / "deeper")]) is None


def test_a_dead_pilot_is_seen_on_the_last_flight_and_others_today(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries, owner = CareerQueries(lambda: connect_db(str(path))), PilotId("career-aster-1")
    change(path, "UPDATE pilots SET startDate = '1917-04-20'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 20), "")
    change(path, "UPDATE missions SET squadron = 'Birch 7'")
    change(path, "UPDATE missions SET squadron = 'Cedar 9' WHERE date = '1917-04-03'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 20), "Cedar 9")
    change(path, "UPDATE pilots SET startDate = '1917-04-01'")  # Behind the last flight, like its squadron.
    assert queries.squadron_day(owner) == ("Cedar 9", date(1917, 4, 3), "Cedar 9")
    change(path, "UPDATE pilots SET status = 'Deceased'")
    assert queries.squadron_day(owner) == ("Cedar 9", date(1917, 4, 3), "Cedar 9")
    change(path, "UPDATE missions SET squadron = '' WHERE date = '1917-04-03'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 3), "Birch 7")
    change(path, "UPDATE missions SET squadron = 'Cedar 9' WHERE date = '1917-04-03'")
    change(path, "UPDATE pilots SET startDate = NULL, status = 'Active'")
    assert queries.squadron_day(owner) == ("Cedar 9", date(1917, 4, 3), "Cedar 9")
    assert queries.squadron_day(PilotId("career-aster-2")) is None


def test_a_pilot_who_has_not_flown_since_joining_has_the_squadron_of_the_service_record(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    queries, owner = CareerQueries(lambda: connect_db(str(path))), PilotId("career-aster-1")

    def joined(day: str, squadron: str, position: int) -> None:
        change(path, "INSERT INTO service_records (pilotId, position, date, time, region, aerodrome, squadron, "
                     "squadronName, aircraft, event) VALUES (?, ?, ?, '09:00', '', '', ?, '', '', '')",
               owner.value, position, day, squadron)

    change(path, "UPDATE pilots SET startDate = '1917-04-20'")
    joined("1917-03-01", "Esc 112", 0)
    joined("1917-04-22", "Esc 9", 1)  # Not yet.
    assert queries.squadron_day(owner) == ("Esc 112", date(1917, 4, 20), "Esc 112")
    change(path, "UPDATE missions SET squadron = 'Cedar 9'")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 20), "Cedar 9")  # Older than the flights.
    joined("1917-04-10", "Esc 57", 2)
    assert queries.squadron_day(owner) == ("Esc 57", date(1917, 4, 20), "Esc 57")
    change(path, "DELETE FROM service_records WHERE date = '1917-04-10'")
    for hour, file in (("04:00", "Cedar 9"), ("20:00", "Esc IX")):  # On the day of the last flight, before and after it.
        joined("1917-04-03", "Esc IX", 3)
        change(path, "UPDATE service_records SET time = ? WHERE position = 3", hour)
        assert queries.squadron_day(owner) == (
            file if file == "Esc IX" else "Cedar Squadron", date(1917, 4, 20), file)
        change(path, "DELETE FROM service_records WHERE position = 3")
    change(path, "DROP TABLE service_records")
    assert queries.squadron_day(owner) == ("Cedar Squadron", date(1917, 4, 20), "Cedar 9")


def test_the_command_joins_the_career_with_the_game_files(game: Path, tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET squadron = 'Cedar 9', startDate = '1917-04-02'")
    change(path, "DELETE FROM missions WHERE date > '1917-04-02'")
    queries = CareerQueries(lambda: connect_db(str(path)))
    owner = PilotId("career-aster-1")
    shown = woff_desktop.DatabasePresentation(queries, SquadronHistory(game)).squadron_period(owner)
    assert isinstance(shown, SquadronPeriod) and shown.base == "Cedar Field"
    assert woff_desktop.DatabasePresentation(queries).squadron_period(owner) is SquadronGap.NO_GAME_FOLDER


def test_a_wrong_game_folder_is_explained(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = career_database(tmp_path)
    missing = tmp_path / "absent"
    assert woff_desktop.main(["--db", str(path), "--game-data", str(missing)]) == 2
    assert "No Squadrons folder" in capsys.readouterr().err


def test_a_bad_date_hides_only_its_own_period(tmp_path: Path) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [
        period(("01", "02", "1917"), ("01", "13", "1917")),
        period(("01", "02", "1917"), ("01", "02", "99999999999")),
        period(("20", "02", "1917"), ("31", "02", "1917"), base="Short Month Field"), SECOND])
    history = SquadronHistory(tmp_path)
    assert _found(history).base == "Cedar Field"
    assert _found(history, on=date(1917, 2, 28)).base == "Short Month Field"
    assert history.period("Cedar 9", date(1917, 2, 1)) is SquadronGap.NO_PERIOD


def test_pilots_beyond_the_stated_count_are_named_and_shared_identifiers_are_not(game: Path) -> None:
    names = game / "TestlandAces.txt"
    extra = ace_record("TestAce2", "Beech")
    names.write_text(names.read_text() + "\n" + "\n".join([*extra, "EOF"]))
    assert _found(SquadronHistory(game)).pilots == (
        _alder(2), HistoricalPilot("TestAce2", "Fictional Beech", "Lieutenant", None, None, ()))
    shared = ace_record("TestAce1", "Homonym")
    names.write_text("\n".join([*names.read_text().splitlines()[:-1], *shared]))
    found = _found(SquadronHistory(game))
    assert ([pilot.name for pilot in found.pilots], found.unnamed_pilots) == (["Fictional Beech"], 1)


def test_every_pilot_of_the_nation_is_named_also_with_a_shared_identifier(game: Path) -> None:
    names = game / "TestlandAces.txt"
    lines = names.read_text().splitlines()
    names.write_text("\n".join([*lines, *ace_record("TestAce2", "Beech"), *ace_record("TestAce2", "Elm"), "EOF"]))
    history = SquadronHistory(game)
    assert {"Fictional Alder", "Fictional Beech", "Fictional Elm"} <= set(history.pilot_names("Cedar 9"))
    names.write_text("unsupported")
    assert history.pilot_names("Cedar 9") == ()


@pytest.mark.parametrize("damage", [lambda path: path.write_text("unsupported"), Path.unlink])
def test_a_squadron_with_the_same_number_never_answers_for_another(game: Path, damage) -> None:
    squadron_file(game, "Birch 9.txt", [period(("01", "03", "1917"), ("31", "03", "1917"), short="Birch 9")])
    history = SquadronHistory(game)
    assert history.pilot_names("Cedar 9")
    damage(game / "Squadrons" / "Cedar 9.txt")
    assert history.pilot_names("Cedar 9") == ()


def test_the_folder_comes_from_the_watched_paths_of_the_config(game: Path, tmp_path: Path) -> None:
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"watch_paths": [str(game / "Pilots")]}))
    folder = woff_desktop._campaign_data(str(config), None)
    assert folder is not None and _found(SquadronHistory(folder)).base == "Cedar Field"
    config.write_text(json.dumps({"watch_paths": [str(tmp_path / "elsewhere" / "Pilots"), "x" * 300]}))
    assert woff_desktop._campaign_data(str(config), None) is None


def test_an_unusable_game_folder_name_is_explained(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = career_database(tmp_path)
    assert woff_desktop.main(["--db", str(path), "--game-data", "x" * 300]) == 2
    assert "[ERROR]" in capsys.readouterr().err


@pytest.mark.parametrize("content", ["", "3\n8\n", "04\n9\n", "x\n9\n"])
def test_unreadable_victories_stay_unknown(game: Path, content: str) -> None:
    (game / "Aces" / "AlderKill.txt").write_text(content)
    assert _found(SquadronHistory(game)).pilots == (_alder(None),)


def test_a_victory_with_an_impossible_date_counts_from_the_day_of_the_next_one(tmp_path: Path) -> None:
    victory_file(tmp_path, "AlderKill.txt", [("01", "10", "1917"), ("01", "17", "1917"), ("21", "10", "1917")])
    assert _victory_days(tmp_path / "Aces" / "AlderKill.txt") == (
        date(1917, 10, 1), date(1917, 10, 21), date(1917, 10, 21))


def test_victories_need_every_stated_record_and_a_real_date(game: Path) -> None:
    days = [("30", "03", "1917"), ("01", "13", "1917")]
    victory_file(game, "AlderKill.txt", days)
    assert _found(SquadronHistory(game)).pilots == (_alder(None),)
    victory_file(game, "AlderKill.txt", days[:1], count="02")
    assert _found(SquadronHistory(game)).pilots == (_alder(None),)
    victory_file(game, "AlderKill.txt", [("", "", "")], count="00")
    assert _found(SquadronHistory(game)).pilots == (_alder(None),)


@pytest.mark.parametrize("total, known", [("00", 0), ("05", None), ("9" * 5000, None), ("x", None)])
def test_an_undated_total_is_never_shown_unless_it_is_zero(
        tmp_path: Path, total: str, known: int | None) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [period(("01", "04", "1917"), ("02", "04", "1917"),
                                                   aces=("TestAce1", "TestAce1"))])
    ace_file(tmp_path).write_text("\n".join(["1", "20", *ace_record("TestAce1", "Alder", total=total)]))
    [pilot] = _found(SquadronHistory(tmp_path)).pilots  # Listed twice, shown once.
    assert pilot.victories == known


@pytest.mark.parametrize("name", ["../Outside.txt", "..\\Outside.txt", "C:Outside.txt", "Outside.bin"])
def test_a_victory_file_name_cannot_point_outside_the_folder(game: Path, name: str) -> None:
    victory_file(game, "Inside.txt", [("30", "03", "1917")])
    (game / "Aces" / "Inside.txt").replace(game / "Outside.txt")
    (game / "TestlandAces.txt").write_text("\n".join(["1", "20", *ace_record("TestAce1", "Alder", victories=name)]))
    assert _found(SquadronHistory(game)).pilots == (_alder(None),)


def test_the_list_puts_the_career_first_and_never_guesses(game: Path) -> None:
    missing = FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED)
    members = (CareerMember(True, "Fictional Aster", "Sergeant", "Active", FieldValue.known(1),
                            FieldValue.known(0), missing, ""),
               CareerMember(False, "Fictional Birch", "", "", missing, missing, missing, "Calm flyer."))
    found = _found(SquadronHistory(game))
    rows, notes = squadron_roster(members, found)
    assert notes == ["1 more listed pilot could not be named.",
                     "Select the name of a historical pilot to read the profile."]
    assert [tuple(row)[:5] for row in rows] == [
        ("Fictional Aster", "Sergeant", "0", "Your pilot. Active. 1 mission.", None),
        ("Fictional Birch", "Rank not available", "Not available",
         "Companion in your career. Status not available. Calm flyer.", None),
        ("Fictional Alder", "Lieutenant", "2", "Historical pilot.", "TestAce1")]
    (game / "Aces" / "AlderKill.txt").unlink()
    assert squadron_roster(members, _found(SquadronHistory(game)))[0][2].victories == "Not available"
    assert squadron_roster(None, SquadronGap.NO_PERIOD) == (
        [], ["The members of this career could not be read."])


def test_the_list_says_who_is_an_observer() -> None:
    missing = FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED)
    members = [CareerMember(False, "Fictional Birch", rank, "", missing, missing, missing, "", "1", observer=True)
               for rank in ("Lieutenant", "")]
    rows, _ = squadron_roster(members, SquadronGap.NO_PERIOD)
    assert [row.rank for row in rows] == ["Lieutenant, observer", "Observer"]


def test_the_observers_come_after_every_pilot(game: Path) -> None:
    missing = FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED)
    members = [CareerMember(name == "Own", f"Fictional {name}", "", "", missing, missing, missing, "", name,
                            observer=name in ("Ash", "Cedar")) for name in ("Own", "Ash", "Birch", "Cedar", "Elm")]
    rows, _ = squadron_roster(members, _found(SquadronHistory(game)))
    assert [row.name for row in rows] == [
        f"Fictional {name}" for name in ("Own", "Birch", "Elm", "Alder", "Ash", "Cedar")]


def test_the_simulator_notes_are_written_out(game: Path) -> None:
    title, lines = squadron_history_card(_found(SquadronHistory(game)))
    assert title == "Squadron history, 1 Apr 1917 to 2 Apr 1917"
    assert "Aircraft and equipment situation: Shortage of aircraft" in lines
    assert "Personnel situation: No problems reported" in lines


def test_the_profile_joins_dated_rank_photo_and_biography(game: Path) -> None:
    photo = picture_file(game, "Aces/Alder.bmp")
    (game / "Aces" / "Alder.txt").write_text(
        "Alder, Fictional\nTestland\n\n   Born in a  caf\u00e9.\n\n  Flew on.\n", encoding="cp1252")
    rank_file(game, "AlderRank.txt", [
        ("TestAce1", ("01", "04", "1917"), ("31", "12", "1917"), "Sergeant"),
        ("TestAce1", ("01", "03", "1917"), ("31", "12", "1917"), "Corporal"),
        ("TestAce3", ("01", "04", "1917"), ("31", "12", "1917"), "Major")])
    history = SquadronHistory(game)
    [pilot] = _found(history).pilots
    assert (pilot.rank, pilot.photo, pilot.biography) == (
        "Sergeant", photo, ("Born in a caf\u00e9.", "Flew on."))
    assert _found(history, on=IN_MARCH).pilots[0].rank == "Corporal"
    (game / "Aces" / "Ranks" / "AlderRank.txt").write_text("damaged")
    (game / "Aces" / "Alder.txt").write_text("Only one line.")
    [pilot] = _found(SquadronHistory(game)).pilots
    assert (pilot.rank, pilot.biography) == ("Lieutenant", ("Only one line.",))


def test_the_emblem_of_the_period_wins_over_the_one_of_the_file(game: Path) -> None:
    assert _found(SquadronHistory(game)).emblem is None
    own = picture_file(game, "Squadrons/Cedar 9.bmp")
    assert _found(SquadronHistory(game)).emblem == own
    dated = picture_file(game, "Squadrons/Cedar 9 (late).bmp", width=9)
    assert _found(SquadronHistory(game)).emblem == dated
    (game / "Squadrons" / "Cedar 9 (late).bmp").write_bytes(dated[:-20])  # Shortened: not a picture.
    assert _found(SquadronHistory(game)).emblem == own


@pytest.mark.parametrize("content", ["", "Alder\nTestland\n\n", "\nAlder\nTestland\n", "long " * 20_000])
def test_a_biography_without_text_or_too_long_is_not_shown(game: Path, content: str) -> None:
    (game / "Aces" / "Alder.txt").write_text(content)
    assert _found(SquadronHistory(game)).pilots[0].biography == ()


def test_picture_and_biography_names_cannot_point_outside_the_folder(game: Path) -> None:
    picture_file(game, "Outside.bmp")
    (game / "Outside.txt").write_text("Text")
    record = ace_record("TestAce1", "Alder")
    record[17], record[18] = "../Outside.bmp", "../Outside.txt"
    (game / "TestlandAces.txt").write_text("\n".join(["1", "20", *record]))
    [pilot] = _found(SquadronHistory(game)).pilots
    assert (pilot.photo, pilot.biography) == (None, ())


def test_a_historical_ace_has_the_medals_of_that_day(tmp_path: Path) -> None:
    squadron_file(tmp_path, "Cedar 9.txt", [period(("01", "01", "1916"), ("31", "01", "1916"), aces=("GermanAce10", "TestAce1"))])
    ace_file(tmp_path)
    (tmp_path / "TestlandAces.txt").write_text("\n".join(
        ["2", "20", *ace_record("GermanAce10", "Boelcke"), *ace_record("TestAce1", "Alder")]), encoding="cp1252")
    boelcke, alder = _found(SquadronHistory(tmp_path), on=date(1916, 1, 12)).pilots
    assert [medal.name for medal in boelcke.medals][-1] == "Orden Pour le Merite" and alder.medals == ()
    assert len(_found(SquadronHistory(tmp_path), on=date(1916, 1, 11)).pilots[0].medals) == 3


def test_a_bar_takes_the_place_of_its_medal_on_the_portrait_only() -> None:
    held = tuple(AceMedal(name, date(1917, 9, 1), True) for name in ("Military Cross", "Military Cross with the 1st bar"))
    pilot = HistoricalPilot("TestAce1", "Fictional Alder", "Captain", 2, None, (), held)
    view = SquadronPeriod("Cedar 9", IN_APRIL, IN_APRIL, IN_APRIL, "", "", (), "", "", "", "", (pilot,), 0, None, ())
    [row], _ = squadron_roster((), view)
    assert row.medals == ("Military Cross with the 1st bar",) and "Medal: Military Cross with the 1st bar" in row.about
