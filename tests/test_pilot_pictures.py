"""The pilot photo and the medal pictures come from the game folders, by exact name only."""
from __future__ import annotations

from pathlib import Path

import pytest
from career_database_support import HOMONYM, OWNER, career_database, change
from squadron_files_support import picture_file

import woff_desktop
from woff.career_queries import CareerQueries
from woff.pilot_pictures import PilotPictures
from woff.ui_contracts import PilotId
from woff_query import connect_db


@pytest.fixture
def game(tmp_path: Path) -> Path:
    (tmp_path / "PilotPhotos").mkdir()
    return tmp_path


def test_the_photo_is_the_numbered_one_of_the_pilots_country(game: Path) -> None:
    german = picture_file(game, "PilotPhotos/Germany/Pilot21.BMP")
    british = picture_file(game, "PilotPhotos/Britain/pilot21.bmp", width=7)
    picture_file(game, "PilotPhotos/Germany/Pilot2.bmp", width=8)
    pictures = PilotPictures(game)
    assert pictures.read("Germany", "21", ()).photo == german
    assert pictures.read("RFC", "21", ()).photo == british
    changed = picture_file(game, "PilotPhotos/Germany/Pilot21.BMP", width=9)
    assert pictures.read("Germany", "21", ()).photo == changed


@pytest.mark.parametrize("nation, photo", [
    ("Germany", "22"), ("Germany", ""), ("Germany", "../Germany/Pilot21"), ("Testland", "21"), ("", "21"),
    ("France", "21")])
def test_no_other_photo_stands_in_for_a_missing_one(game: Path, nation: str, photo: str) -> None:
    picture_file(game, "PilotPhotos/Germany/Pilot21.bmp")
    assert PilotPictures(game).read(nation, photo, ()).photo is None


def test_a_medal_needs_its_exact_name_and_the_pilots_country(game: Path) -> None:
    french = picture_file(game, "Medals/(France) Fictional Cross.bmp")
    belgian = picture_file(game, "Medals/(Belgium) Fictional Cross .bmp", width=7)
    (game / "Medals" / "(France) Fictional Cross with bar and Info.jpg").write_bytes(b"\xff\xd8")
    pictures = PilotPictures(game)
    names = ("Fictional Cross", "Fictional Cross with bar", "Cross", "../Fictional Cross")
    assert pictures.read("France", "", names).medals == {"Fictional Cross": french}
    assert pictures.read("Belgium", "", names).medals == {"Fictional Cross": belgian}
    assert pictures.read("Germany", "", names).medals == {}


@pytest.mark.parametrize("name", [
    "Fictional Cross with the 1st bar", "fictional cross with the 2nd Bar", "Fictional Cross avec Palme de bronze",
    "Fictional Cross avec 2 Palmes d'argent", "Fictional Cross avec 8 Palmes de bronze "])
def test_a_medal_with_bar_or_palms_shows_the_picture_of_the_medal(game: Path, name: str) -> None:
    plain = picture_file(game, "Medals/(France) Fictional Cross.bmp")
    picture_file(game, "Medals/(Britain) Fictional Cross.bmp", width=7)
    assert PilotPictures(game).read("France", "", (name,)).medals == {name: plain}
    assert PilotPictures(game).read("Germany", "", (name,)).medals == {}


def test_a_picture_of_the_bar_itself_comes_first(game: Path) -> None:
    name = "Fictional Cross with the 1st bar"
    picture_file(game, "Medals/(Britain) Fictional Cross.bmp")
    own = picture_file(game, f"Medals/(Britain) {name}.bmp", width=7)
    assert PilotPictures(game).read("RFC", "", (name,)).medals == {name: own}
    # A doubtful or unreadable picture of the bar is not replaced by the plain one.
    second = game / "Medals" / f"(Britain) {name} .bmp"
    second.write_bytes(own)
    assert PilotPictures(game).read("RFC", "", (name,)).medals == {}
    second.unlink()
    (game / "Medals" / f"(Britain) {name}.bmp").write_bytes(own[:-10])
    assert PilotPictures(game).read("RFC", "", (name,)).medals == {}


@pytest.mark.parametrize("name", [
    "Fictional Cross with bar", "Fictional Cross & Oak leaf cluster", "Fictional Cross avec etoile",
    "Fictional Cross mit Schwertern", " with the 1st bar"])
def test_other_additions_to_a_name_are_not_guessed(game: Path, name: str) -> None:
    picture_file(game, "Medals/(France) Fictional Cross.bmp")
    assert PilotPictures(game).read("France", "", (name,)).medals == {}


def test_two_files_for_one_medal_show_neither(game: Path) -> None:
    picture_file(game, "Medals/(France) Fictional Cross.bmp")
    picture_file(game, "Medals/(France) Fictional Cross .bmp", width=7)
    assert PilotPictures(game).read("France", "", ("Fictional Cross",)).medals == {}


def _card(game: Path, name: str, text: bytes = b"card") -> bytes:
    data = b"\xff\xd8" + text + b"\xff\xd9"
    (game / "Medals").mkdir(exist_ok=True)
    (game / "Medals" / name).write_bytes(data)
    return data


def test_a_card_needs_the_whole_name_and_the_pilots_country(game: Path) -> None:
    plain = _card(game, "(Britain) Fictional Cross and Info.jpg", b"plain")
    bar = _card(game, "(Britain) Fictional Cross with the 1st bar and info.JPG", b"bar")
    _card(game, "(France) Fictional Star and Info.jpg")
    _card(game, "(Britain) Fictional Order and paper.jpg")
    names = ("Fictional Cross", "Fictional Cross with the 1st bar", "Fictional Cross with the 2nd bar",
             "Fictional Star", "Fictional Order")
    pictures = PilotPictures(game)
    assert pictures.read("RFC", "", names).cards == {names[0], names[1]}
    assert [pictures.card("RFC", name) for name in names] == [plain, bar, None, None, None]
    assert pictures.card("Testland", names[0]) is None


def test_a_doubtful_or_damaged_card_is_not_shown(game: Path) -> None:
    data = _card(game, "(Britain) Fictional Cross and Info.jpg")
    _card(game, "(Britain)  Fictional Cross and Info.jpg")
    pictures = PilotPictures(game)
    assert pictures.read("RFC", "", ("Fictional Cross",)).cards == set()
    assert pictures.card("RFC", "Fictional Cross") is None
    (game / "Medals" / "(Britain)  Fictional Cross and Info.jpg").unlink()
    assert pictures.card("RFC", "Fictional Cross") == data
    (game / "Medals" / "(Britain) Fictional Cross and Info.jpg").write_bytes(data + b"\0\r\n")
    assert pictures.card("RFC", "Fictional Cross") == data + b"\0\r\n"
    for damaged in (data[:-2], b"BM" + data):
        (game / "Medals" / "(Britain) Fictional Cross and Info.jpg").write_bytes(damaged)
        assert pictures.card("RFC", "Fictional Cross") is None


def test_damaged_and_missing_files_show_nothing(tmp_path: Path) -> None:
    empty = PilotPictures(tmp_path).read("Germany", "21", ("Fictional Cross",))
    assert (empty.photo, empty.medals, empty.cards) == (None, {}, set())
    for name in ("PilotPhotos/Germany/Pilot21.bmp", "Medals/(Germany) Fictional Cross.bmp"):
        data = picture_file(tmp_path, name)
        (tmp_path / name).write_bytes(data[:-10])
    damaged = PilotPictures(tmp_path).read("Germany", "21", ("Fictional Cross",))
    assert (damaged.photo, damaged.medals) == (None, {})


def test_each_career_asks_for_its_own_pictures(tmp_path: Path) -> None:
    database = career_database(tmp_path)
    change(database, "UPDATE pilots SET photo = '3'")
    british = picture_file(tmp_path, "PilotPhotos/Britain/Pilot3.bmp")
    german = picture_file(tmp_path, "PilotPhotos/Germany/Pilot3.bmp", width=7)
    medal = picture_file(tmp_path, "Medals/(Britain) Fictional Cross.bmp")
    queries = CareerQueries(lambda: connect_db(str(database)))
    window = woff_desktop.DatabasePresentation(queries, pictures=PilotPictures(tmp_path))
    first, second = window.pictures(PilotId(OWNER)), window.pictures(PilotId(HOMONYM))
    assert (first.photo, first.medals) == (british, {"Fictional Cross": medal})
    assert (second.photo, second.medals) == (german, {})
    card = _card(tmp_path, "(Britain) Fictional Cross and Info.jpg")
    assert window.medal_card(PilotId(OWNER), "Fictional Cross") == card
    assert window.medal_card(PilotId(HOMONYM), "Fictional Cross") is None
    bare = woff_desktop.DatabasePresentation(queries)
    assert bare.pictures(PilotId(OWNER)).photo is None and bare.medal_card(PilotId(OWNER), "Fictional Cross") is None
