"""The dated medals of the historical aces, a list of the project with its sources in docs/ace-medals.md."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from ..ace_medals import _MEDALS, medals_of

DOCUMENT = Path(__file__).resolve().parents[2] / "docs/ace-medals.md"


def _names(identifier: str, surname: str, on: date) -> list[str]:
    return [medal.name for medal in medals_of(identifier, surname, on)]


def test_a_medal_appears_on_its_day_and_not_before() -> None:
    assert _names("GermanAce10", "Boelcke", date(1916, 1, 11)) == [
        "Eisernes Kreuz 2 Klasse", "Eisernes Kreuz 1 Klasse", "Kreuz der Ritter des Koniglichen Hausordens von Hohenzollern"]
    assert _names("GermanAce10", "Boelcke", date(1916, 1, 12))[-1] == "Orden Pour le Merite"


def test_a_medal_known_by_its_month_appears_when_the_month_is_over() -> None:
    assert _names("FrenchAce01", "Fonck", date(1916, 8, 30)) == []
    [medal] = medals_of("FrenchAce01", "Fonck", date(1916, 8, 31))
    assert (medal.name, medal.day, medal.whole_day) == ("Medaille Militaire", date(1916, 8, 31), False)


def test_another_man_with_the_number_of_an_ace_has_none_of_his_medals() -> None:
    assert medals_of("GermanAce10", "Birch", date(1918, 11, 11)) == ()
    assert medals_of("GermanAce817", "Boelcke", date(1918, 11, 11)) == ()


@pytest.mark.parametrize("key", sorted(_MEDALS))
def test_every_list_is_in_order_inside_the_war_and_documented(key: tuple[str, str]) -> None:
    medals = medals_of(*key, date(1919, 12, 31))
    assert medals and len(medals) == len(_MEDALS[key]) == len({medal.name for medal in medals})
    days = [medal.day for medal in medals]
    assert days == sorted(days) and date(1914, 8, 1) <= days[0] and days[-1] <= date(1919, 12, 31)
    rows = [line for line in DOCUMENT.read_text(encoding="utf-8").splitlines() if line.startswith(f"| {key[0]} |")]
    written = [medal for row in rows for medal in re.findall(r"(\d{4}-\d{2}(?:-\d{2})?) ([^;|]+)", row.split("|")[3])]
    assert [(day, name.strip()) for day, name in written] == list(_MEDALS[key])
    assert all("https://" in row.split("|")[4] for row in rows)
