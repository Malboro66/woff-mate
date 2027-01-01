"""The page of a companion in a career without a squadron story, over invented careers."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from test_pilot_papers_page import _window

from woff.career_queries import CareerQueries
from woff.career_views import PilotPapers
from woff.ui_contracts import PilotId

_SETUP = r"""
from PySide6.QtWidgets import QPushButton
from woff.p0_desktop.items import ItemsCard, PaperSheet
from woff.p0_desktop.squadron import SquadronRoster
from woff.p0_desktop.story import CompanionPage
w.career.setCurrentIndex(w.career.findData(OWNER)); w.navigate('SQD-01'); app.processEvents()
def names(): return w.page.findChildren(SquadronRoster)[0].companions
def page(): return w.page.findChild(CompanionPage)
def paper(): return next(b for b in w.page.findChildren(QPushButton) if b.accessibleName().startswith('Open the '))
"""


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'French', rank = 'Sergent', enlisted = '1917-03-20' WHERE id = ?", OWNER)
    change(path, "UPDATE squad_members SET fName = 'Luc', sName = 'Example', rank = 'Caporal', status = 'In Service', "
                 "missions = 7, birthDate = '1895-02-03', evidenceLocation = 'Example,\tRh\u00f4ne\t', role = '', "
                 "bio = 'He keeps bees.', medals = 'Fictional Cross' WHERE id = 'w-1'")
    return path


def test_a_companion_has_a_page_without_a_story(path: Path) -> None:
    _window(path, _SETUP + r"""
names()['w-1'].click(); app.processEvents(); assert page() is not None
shown = said()
for words in ('Luc Example', 'Caporal', 'In Service', '7', '3 Feb 1895, Example, Rh\u00f4ne', 'Fictional Cross', 'He keeps bees.'):
    assert words in shown, (words, shown)
assert 'Badge and papers' in shown
buttons()['Back to the squadron'].click(); app.processEvents()
assert page() is None and w.focusWidget() is names()['w-1']
""")


def test_the_paper_of_a_companion_returns_to_his_page(path: Path) -> None:
    _window(path, _SETUP + r"""
names()['w-1'].click(); app.processEvents(); paper().click(); app.processEvents()
sheet = w.page.findChild(PaperSheet); assert sheet is not None and page() is None
assert sheet._sheet.accessibleDescription() == 'Luc Example'  # The game gives no date and no number.
buttons()['Back to Luc Example'].click(); app.processEvents()
assert page() is not None and w.focusWidget() is paper()
paper().click(); w.navigate('DOS-01'); w.navigate('SQD-01'); assert w.page.findChild(PaperSheet) is None
""")


def test_an_observer_has_a_page_but_no_papers_of_a_pilot(path: Path) -> None:
    change(path, "UPDATE squad_members SET role = 'observer', medals = ''")
    _window(path, _SETUP + r"""
names()['w-1'].click(); app.processEvents()
assert 'Caporal, observer' in said() and 'Medals' not in said() and w.page.findChild(ItemsCard) is None
""")


def test_what_the_game_does_not_say_of_a_companion_stays_blank(path: Path) -> None:
    def papers() -> PilotPapers | None:
        notes = CareerQueries(lambda: sqlite3.connect(path)).notes(PilotId(OWNER))
        assert notes.members is not None and notes.members[0].papers is None
        return notes.members[1].papers
    one = papers()
    assert one is not None
    assert (one.holder, one.birth_place, one.number, one.date) == ("Luc Example", "Example, Rh\u00f4ne", "", "")
    assert (one.items.badge, one.items.paper) == ("badge-france", "paper-france")
    change(path, "UPDATE pilots SET enlisted = NULL")
    assert papers() is not None


def _companion(path: Path) -> PilotPapers | None:
    notes = CareerQueries(lambda: sqlite3.connect(path)).notes(PilotId(OWNER))
    assert notes.members is not None
    return notes.members[1].papers


def test_a_companion_whose_seat_is_unknown_has_no_papers(path: Path) -> None:
    change(path, "UPDATE squad_members SET role = NULL")  # Stored before the seat was read.
    assert _companion(path) is None


def test_the_royal_air_force_does_not_take_the_eagle_from_the_naval_companions(path: Path) -> None:
    change(path, "UPDATE pilots SET nation = 'Britain', enlisted = '1917-08-20', squadron = 'RAF Example' WHERE id = ?", OWNER)
    change(path, "UPDATE squad_members SET rank = 'Captain'")
    for position, (name, day) in enumerate((("RNAS Example", "1917-08-20"), ("RAF Example", "1918-04-01"))):
        change(path, "INSERT INTO service_records VALUES (?, ?, '08:00', '', '', 'Defence Flight Example', ?, '', '', ?)",
               OWNER, day, name, position)
    found = _companion(path)
    assert found is not None and (found.items.badge, found.items.paper) == ("badge-rnas", "paper-royal-aero-club")
    # After a transfer, the squadron of today tells their service.
    change(path, "INSERT INTO service_records VALUES (?, '1918-05-01', '08:00', '', '', 'RFC-11', '11 RAF', '', '', 2)", OWNER)
    found = _companion(path)
    assert found is not None and found.items.badge == "badge-rfc"
