"""The insignia of the rank in the Pilot Dossier, over invented careers."""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from squadron_files_support import ace_record, period, squadron_file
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


# Every rank in the installed files of historical pilots that has a drawing, listed on 2027-01-02.
ACES = {
    "Belgium": ("1.eme Lieutenant", "Capitaine", "Sergent", "Sous Lieutenant"),
    "Britain": ("Captain", "Colonel", "Flight Commander", "Flight Lieutenant", "Flight Sergeant",
                "Flight Sub-Lieutenant", "Lieutenant", "Lieutenant Colonel", "Major", "Second Lieutenant",
                "2nd Lieutenant", "Sergeant", "Squadron Commander"),
    "France": ("Adjudant", "Adjudant Chef", "Adjudant-Chef", "Aspirant", "Brigadier", "Capitaine", "Caporal",
               "Chef de Bataillon", "Chef d'Escadron", "Chef d'Escadrons", "Lieutenant", "Marechal-des-Logis",
               "Sergent", "Sous Lieutenant"),
    "Germany": ("Feldwebel", "Flugmaat", "Flugmeister", "Flugobermaat", "Gefreiter", "Hauptmann", "Hauptmann d R",
                "Leutnant", "Leutnant d L", "Leutnant d R", "Leutnant d R d MA", "Leutnant d R d MI",
                "Leutnant d.R.", "Leutnant zur See", "Leutnant zur See d R", "Oberflugmaat", "Oberflugmeister",
                "Oberleutenant", "Oberleutnant", "Oberleutnant d R", "Oberleutnant zur See",
                "Offizierstellvertreter", "Rittmeister", "Sergeant", "Unteroffizier", "Vizefeldwebel",
                "Vizeflugmeister"),
    "USA": ("2nd Lieutenant", "Captain", "First Lieutenant", "Lieutenant", "Lieutenant Colonel", "Major"),
}


def test_the_ranks_of_the_historical_pilots_have_a_drawing() -> None:
    for nation, ranks in ACES.items():
        for rank in ranks:
            drawing = rank_insignia(nation, rank, LATE)
            assert drawing and (DRAWINGS / f"{drawing}.svg").is_file(), (nation, rank)
    assert rank_insignia("Germany", "Leutnant zur See d R", LATE) == "ger-leutnant-zur-see"
    assert not any(rank_insignia(nation, rank, LATE) for nation, rank in (
        ("Germany", "KuK Hauptmann"), ("Germany", "Flieger"), ("France", "Captain"), ("Britain", "Major-General")))


def test_squadron_shows_the_rank_of_every_member(tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'German', rank = 'Feldwebel', squadron = 'Cedar 9' WHERE id = ?", OWNER)
    change(path, "UPDATE squad_members SET rank = 'Oberleutnant', role = 'observer' WHERE id = 'w-1'")
    squadron_file(tmp_path, "Cedar 9.txt", [period(
        ("01", "04", "1917"), ("05", "04", "1917"), short="Cedar 9", nation="Germany", aces=("A1", "A2", "A3"))])
    lines = ["3", "20"]
    for number, rank in enumerate(("Leutnant d R", "Offizierstellvertreter", "Flieger"), 1):
        record = ace_record(f"A{number}", f"Pilot{number}")
        record[16] = rank
        lines += record
    (tmp_path / "GermanyAces.txt").write_text("\n".join(lines), encoding="cp1252")
    done = subprocess.run([sys.executable, "-c", SQUADRON, str(path)], cwd=DRAWINGS.parents[2], capture_output=True,
                          text=True, timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stdout + done.stderr


SQUADRON = """
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel
from woff.career_queries import CareerQueries
from woff.p0_desktop.squadron import ManCard
from woff.p0_desktop.widgets import GamePicture
from woff.p0_desktop.window import P0Window
from woff.pilot_pictures import PilotPictures
from woff.squadron_history import SquadronHistory
from woff_desktop import DatabasePresentation
from woff_query import connect_db
app = QApplication([]); folder = Path(sys.argv[1]).parent
w = P0Window(live=DatabasePresentation(CareerQueries(lambda: connect_db(sys.argv[1])), SquadronHistory(folder), PilotPictures(folder)))
w.show(); w.career.setCurrentIndex(next(i for i in range(w.career.count()) if 'Cedar 9' in w.career.itemText(i)))
def ranks(of):
    app.processEvents(); app.processEvents()
    return [p for p in of.findChildren(GamePicture) if p.accessibleName().startswith('Insignia of the rank ') and p.isVisibleTo(w)]
def said(): return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w)]
def name(picture): return picture.accessibleName().removeprefix('Insignia of the rank ')
w.navigate('SQD-01')
for width in (1440, 1056, 680):
    w.resize(width, 800); app.processEvents()
    assert sorted(map(name, ranks(w.page))) == ['Feldwebel', 'Leutnant d R', 'Oberleutnant', 'Offizierstellvertreter'], width
    assert not w.scroll_area.horizontalScrollBar().maximum()
    for card in w.page.findChildren(ManCard):
        for label in card.findChildren(QLabel):
            longest = max((label.fontMetrics().horizontalAdvance(word) for word in label.text().split()), default=0)
            assert longest <= label.width(), (width, label.text(), longest, label.width())
            for picture in ranks(card):
                assert label is picture or not label.geometry().intersects(picture.geometry()), (width, label.text())
assert 'Flieger' in said()
def page(opens, rank, words):
    w.navigate('SQD-01'); opens()
    for width in (1440, 680, 1000, 1440):
        w.resize(width, 800); app.processEvents(); shown, = ranks(w.page); app.processEvents()
        assert name(shown) == rank and words in said() and 'Rank' not in said(), (width, said())
        top = shown.mapTo(w.page, shown.rect().topLeft()); status = next(l for l in w.page.findChildren(QLabel) if l.text() in ('Status', 'Squadron') and l.objectName() == 'paperMuted')
        assert (top.y() > status.mapTo(w.page, status.rect().topLeft()).y()) == (width < 1440), width
        assert not w.scroll_area.horizontalScrollBar().maximum()
        label, = [l for l in shown.parentWidget().findChildren(QLabel) if l.text() == words]
        assert label.y() >= shown.y() + shown.height() and label.height() >= label.heightForWidth(label.width()), (width, words)
        assert max(label.fontMetrics().horizontalAdvance(word) for word in words.split()) <= label.width(), (width, words)
        assert shown.parentWidget().height() >= label.y() + label.height()
page(lambda: w._open_companion('w-1'), 'Oberleutnant', 'Oberleutnant, observer')
page(lambda: w._open_profile('A2'), 'Offizierstellvertreter', 'Offizierstellvertreter')
w._open_profile('A3'); assert not ranks(w.page) and {'Rank', 'Flieger'} <= set(said())
"""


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
