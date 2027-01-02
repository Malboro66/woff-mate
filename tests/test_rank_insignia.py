"""The insignia of the rank in the Pilot Dossier, over invented careers."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from test_pilot_papers_page import _window

from woff.rank_insignia import rank_insignia
from woff.rpg_ranks import RANK_ORDER

DRAWINGS = Path(__file__).resolve().parents[1] / "woff/assets/insignia"
LATE = date(1918, 3, 1)


@pytest.mark.parametrize(("nation", "service"), [
    ("RFC", "British RFC and RAF"), ("RAF", "British RFC and RAF"), ("Britain", "British RNAS"),
    ("RNAS", "British RNAS"), ("American", "American"), ("French", "French"), ("Belgian", "Belgian"), ("German", "German"),
    ("German", "German naval")])
def test_every_step_of_these_services_has_its_own_drawing(nation: str, service: str) -> None:
    found = [{rank_insignia(nation, rank, LATE) for rank in group} for group in RANK_ORDER[service]]
    assert all(len(names) == 1 for names in found) and len(set.union(*found)) == len(found)
    assert all((DRAWINGS / f"{name}.svg").is_file() for name in set.union(*found))


@pytest.mark.parametrize(("rank", "day", "drawing"), [
    ("Flight Commander", "1917-05-31", "rnas-flight-lieutenant"),
    ("Flight Commander", "1917-06-01", "rnas-flight-commander"),
    ("Squadron Commander", "1917-05-31", "rnas-squadron-commander-early"),
    ("Squadron Commander", "1917-06-01", "rnas-squadron-commander"),
    ("Flight Sub-Lieutenant", "1915-05-31", "rnas-flight-sub-lieutenant")])
def test_the_stars_of_the_navy_begin_in_june_1917(rank: str, day: str, drawing: str) -> None:
    assert rank_insignia("RNAS", rank, date.fromisoformat(day)) == drawing
    assert (DRAWINGS / f"{drawing}.svg").is_file()


@pytest.mark.parametrize(("nation", "rank"), [
    ("Belgian", "Lieutenant"), ("French", "Captain"), ("German", "Lieutenant"), ("Atlantis", "Captain"), ("RFC", ""), ("RFC", "1st Lieutenant")])
def test_a_rank_without_a_drawing_has_none(nation: str, rank: str) -> None:
    assert rank_insignia(nation, rank, LATE) == ""


def test_the_dossier_shows_the_rank_of_today(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'RNAS', rank = 'Squadron Commander', squadron = '1 Sqn RNAS' WHERE id = ?", OWNER)
    _window(path, """
from woff.p0_desktop.widgets import GamePicture
def insignia():
    app.processEvents(); app.processEvents()
    return [p for p in w.page.findChildren(GamePicture) if p.accessibleName().startswith('Insignia')]
for width in (1440, 1280, 1160, 1056, 900, 680, 1280):
    w.resize(width, 800)
    shown, = insignia()
    assert shown.accessibleName() == 'Insignia of the rank Squadron Commander' and shown.isVisibleTo(w)
    name, = [l for l in shown.parentWidget().findChildren(QLabel) if l.text() == 'Squadron Commander']
    assert name.y() >= shown.y() + shown.height() and name.height() >= name.heightForWidth(name.width())
    assert 'Squadron Commander' in said() and not w.scroll_area.horizontalScrollBar().maximum()
""")
    change(path, "UPDATE pilots SET nation = 'Belgian', rank = 'Captain' WHERE id = ?", OWNER)
    _window(path, """
from woff.p0_desktop.widgets import GamePicture
app.processEvents()
assert not [p for p in w.page.findChildren(GamePicture) if p.accessibleName().startswith('Insignia')]
""")


@pytest.mark.parametrize("rank", ["Oberflugmeister", "Unteroffizier", "Oberleutnant zur See", "Vizefeldwebel"])
def test_no_word_of_a_rank_is_broken(tmp_path: Path, rank: str) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'German', rank = ? WHERE id = ?", rank, OWNER)
    _window(path, f"RANK = {rank!r}" + """
from woff.p0_desktop.items import RankCard
def name():
    app.processEvents(); app.processEvents()
    card, = w.page.findChildren(RankCard); label, = [l for l in card.findChildren(QLabel) if l.text() == RANK]
    return label
w.resize(1440, 800); before = name().height()
for width in (680, 1056, 1440):
    w.resize(width, 800); label = name()
    assert max(label.fontMetrics().horizontalAdvance(word) for word in RANK.split()) < label.width(), width
    assert not w.scroll_area.horizontalScrollBar().maximum()
assert name().height() == before
""")
