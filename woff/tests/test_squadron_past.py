"""The project's own record of a squadron, never beyond the day of the campaign."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from woff.squadron_past import SquadronPast, squadron_past

ASSETS = Path(__file__).resolve().parents[1] / "assets/squadrons"


def _past(day: str, name: str = "Escadrille N 112") -> SquadronPast:
    found = squadron_past(name, date.fromisoformat(day))
    assert found is not None
    return found


@pytest.mark.parametrize("name", ["Escadrille N 112", "Esc N 112", "esc spa 112", "Esc 112", "Esc N 112 GC 15",
                                  "Escadrille VB 112", "Esc V 29", "Escadrille N.112", "Esc N  112"])
def test_every_name_of_the_squadron_finds_it(name: str) -> None:
    assert _past("1917-04-20", name).chapters[-1].name == "N 112"


@pytest.mark.parametrize("name", ["", "112 Squadron RFC", "RFC-112", "Jasta 112", "Esc 1120", "Esc N 12", "Esc 29",
                                  "Esc SPA 29", "Esc N 57 GC 112"])
def test_another_squadron_has_no_record(name: str) -> None:
    assert squadron_past(name, date(1917, 4, 20)) is None


def test_the_day_of_the_approved_drawing() -> None:
    past = _past("1917-04-20")
    assert [one.name for one in past.chapters] == ["V 29", "VB 112", "N 112"]
    bomber, now = past.chapters[1:]
    assert (bomber.starts_on, bomber.ends_on, now.ends_on) == (date(1915, 5, 15), date(1916, 6, 10), None)
    assert now.work == "Fighters. Nieuport XI to 24, SPAD VII."
    assert [one.name for one in now.commanders] == ["Ltt Georges Vincens"]
    assert [one.name for one in now.bases] == ["Plateau de Malz\u00e9ville", "Lemmes", "Chipilly", "Moreuil",
                                               "Grivesnes", "La Cheppe", "La Noblette"]
    assert [one.whole_day for one in now.bases].count(False) == 1


@pytest.mark.parametrize(("day", "names", "work", "base", "commander"), [
    ("1914-09-01", 1, "Two-seaters. Voisin L.", "Bois d'Arcy, Issy, St-Cyr", "Cne Alexandre Sourdeau"),
    ("1916-06-10", 2, "Bombers. Voisin, then Nieuport XIV.", "Plateau de Malz\u00e9ville", "Ltt Georges Vincens"),
    ("1916-06-11", 3, "Fighters. Nieuport XI and 16.", "Plateau de Malz\u00e9ville", "Ltt Georges Vincens"),
    ("1917-05-04", 3, "Fighters. Nieuport XI to 24, SPAD VII.", "La Noblette", "Cne Pierre M\u00e9rat"),
    ("1917-12-01", 4, "Fighters. SPAD VII.", "Beauz\u00e9e-sur-Aire", "Cne Pierre M\u00e9rat"),
    ("1918-11-11", 4, "Fighters. SPAD VII and, in 1918, XII and XIII.", "Ch\u00e2telet-sur-Retourne",
     "Cne Pierre M\u00e9rat"),
])
def test_what_is_in_force_on_a_day(day: str, names: int, work: str, base: str, commander: str) -> None:
    chapters = _past(day).chapters
    now = chapters[-1]
    assert (len(chapters), now.work) == (names, work)
    assert (now.bases[-1].name, now.commanders[-1].name) == (base, commander)


def test_a_change_known_by_its_month_ends_the_earlier_name_in_that_month() -> None:
    fighter, spad = _past("1918-02-01").chapters[2:]
    assert (fighter.ends_on, fighter.whole_end) == (date(1917, 12, 1), False)
    assert (spad.starts_on, spad.whole_start) == (date(1917, 12, 1), False)


def test_no_day_of_the_war_tells_what_comes_later() -> None:
    day = date(1914, 9, 1)
    while day <= date(1918, 11, 11):
        past = squadron_past("Esc N 112", day)
        assert past is not None
        for chapter in past.chapters:
            for entries in (chapter.commanders, chapter.bases):
                dates = [one.since for one in entries]
                assert dates and max(dates) <= day and dates == sorted(dates)
            assert chapter.starts_on <= day
        assert [one.ends_on is None for one in past.chapters] == [False] * (len(past.chapters) - 1) + [True]
        day += timedelta(days=1)
    assert squadron_past("Esc N 112", date(1914, 8, 31)) is None


def test_the_emblem_appears_with_the_nieuports() -> None:
    assert (_past("1916-06-10").emblem, _past("1916-06-10").emblem_text) == ("", "")
    worn = _past("1916-06-11")
    assert (ASSETS / worn.emblem).is_file() and "two vertical red bands" in worn.emblem_text
