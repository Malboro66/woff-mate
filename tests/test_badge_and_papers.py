"""The badge and the filled paper of the Pilot Dossier, over invented careers."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change
from test_pilot_papers_page import _window

from woff.career_queries import CareerQueries
from woff.pilot_papers import read_day, suggested_document
from woff.starting_items import StartingItems, starting_items, suggested_kingdom
from woff.ui_contracts import PilotId

ITEMS = Path(__file__).resolve().parents[1] / "woff/assets/items"


def _items(nation: str, joined: str, rank: str = "Sergeant", squadron: str = "", today: str = "") -> StartingItems:
    day = date.fromisoformat(joined)
    document = suggested_document(nation, rank, day, "career")
    return starting_items(nation, rank, document.name if document else "", day,
                          date.fromisoformat(today) if today else None, suggested_kingdom(nation, rank, squadron))


@pytest.mark.parametrize(("found", "badge", "paper"), [
    (_items("French", "1916-06-10"), "", "paper-france"),
    (_items("French", "1916-06-10", today="1916-08-31"), "", "paper-france"),
    (_items("French", "1916-06-10", today="1916-09-01"), "badge-france", "paper-france"),
    (_items("Belgian", "1917-06-01"), "badge-belgium", "paper-belgium"),
    (_items("American", "1918-05-01"), "badge-usa", "paper-usa"),
    (_items("German", "1917-08-10", "Leutnant", "Jasta 2"), "badge-prussia", "paper-germany"),
    (_items("German", "1917-08-10", "Leutnant", "Jasta 16b"), "badge-bavaria", "paper-germany"),
    (_items("German", "1917-08-10", "Leutnant", "Jasta 35"), "badge-bavaria", "paper-germany"),
    (_items("German", "1917-08-10", "Leutnant zur See", "MFJ 1"), "badge-german-navy", ""),
    (_items("RFC", "1916-03-02", "2nd Lieutenant"), "badge-rfc", "paper-royal-aero-club"),
    (_items("RFC", "1917-03-02", "2nd Lieutenant"), "badge-rfc", "paper-rfc"),
    (_items("RFC", "1917-03-02", "Sergeant"), "badge-rfc", ""),  # The form is for officers.
    (_items("RFC", "1917-03-02", ""), "badge-rfc", ""),
    (starting_items("RFC", "2nd Lieutenant", "RFC graduation certificate", None, None, ""), "badge-rfc", ""),
    (_items("RFC", "1918-07-02", "2nd Lieutenant"), "badge-raf", ""),
    (_items("RNAS", "1916-11-02", "Flight Sub-Lieutenant"), "badge-rnas", "paper-royal-aero-club"),
    (_items("Britain", "1916-11-02", "Squadron Commander"), "badge-rnas", "paper-royal-aero-club"),
    (_items("RNAS", "1918-06-02", "Flight Sub-Lieutenant"), "badge-raf", "paper-royal-aero-club"),
    (_items("Atlantis", "1917-03-02"), "", ""),
])
def test_what_each_pilot_begins_with(found: StartingItems, badge: str, paper: str) -> None:
    assert (found.badge, found.paper) == (badge, paper)
    assert bool(found.badge_name) == bool(badge) and bool(found.paper_name) == bool(paper)
    for name in filter(None, (badge, paper)):
        assert len(list(ITEMS.glob(f"{name}.*"))) == 1


def test_an_rnas_flight_with_army_ranks_has_the_eagle(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'Britain', rank = 'Lieutenant', enlisted = '1915-04-01', "
                 "squadron = 'Defence Flight Example' WHERE id = ?", OWNER)
    def items() -> StartingItems:
        papers = CareerQueries(lambda: sqlite3.connect(path)).papers(PilotId(OWNER))
        assert papers is not None
        return papers.items
    assert (items().badge, items().paper) == ("badge-rnas", "paper-royal-aero-club")
    change(path, "UPDATE pilots SET squadron = 'Example Flight' WHERE id = ?", OWNER)
    assert items().badge == "badge-rfc"
    change(path, "INSERT INTO service_records VALUES (?, '1915-04-01', '08:00', '', '', 'Example Flight', "
                 "'RNAS Example', '', '', 0)", OWNER)
    assert items().badge == "badge-rnas"


def test_a_transfer_does_not_change_the_badge(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'German', rank = 'Leutnant', enlisted = '1917-03-01', squadron = 'Jasta 2' "
                 "WHERE id = ?", OWNER)
    for position, squadron in enumerate(("", "Jasta 16b", "Jasta 2")):  # The game may leave the first one open.
        change(path, "INSERT INTO service_records VALUES (?, ?, '08:00', '', '', ?, ?, '', '', ?)",
               OWNER, f"1917-0{position + 3}-01", squadron, squadron, position)
    papers = CareerQueries(lambda: sqlite3.connect(path)).papers(PilotId(OWNER))
    assert papers is not None and papers.items.badge == "badge-bavaria"


@pytest.mark.parametrize(("written", "read"), [
    ("22 May 1917", (date(1917, 5, 22), True)), ("May 1917", (date(1917, 5, 15), False)),
    ("in the spring", None), ("", None)])
def test_the_date_of_the_player_is_read_with_what_it_leaves_open(written: str, read: object) -> None:
    assert read_day(written) == read


_SETUP = r"""
from dataclasses import replace
from datetime import datetime
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QPushButton
from woff.p0_desktop import items as module
from woff.p0_desktop.items import ItemsCard, PaperSheet, marks, paper_picture
from woff.starting_items import StartingItems
from woff.ui_contracts import FieldValue
def words(papers): return [mark.words for mark in marks(papers)]
papers = live.papers(PilotId(OWNER)); w.career.setCurrentIndex(w.career.findData(OWNER)); w.navigate('DOS-01')
"""


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET name = '\u00c9tienne Vasseur', nation = 'French', rank = 'Sergent', "
                 "birthDate = '1894-09-11', birthPlace = 'Rouen', enlisted = '1917-03-20' WHERE id = ?", OWNER)
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, '5000', '2 Dec 1916', '')", OWNER)
    return path


def test_the_paper_opens_and_returns_to_its_name(path: Path) -> None:
    _window(path, _SETUP + r"""
card = lambda: w.page.findChild(ItemsCard); sheet = lambda: w.page.findChild(PaperSheet)
def opener(): return next(b for b in w.page.findChildren(QPushButton) if b.accessibleName() == "Open the Military pilot's brevet")
assert card() is not None and 'Badge and papers' in said() and 'No. 5000, 2 Dec 1916' in said()
opener().click(); app.processEvents(); assert card() is None and sheet() is not None
assert sheet()._sheet.accessibleDescription() == '2 d\u00e9cembre 1916, \u00c9tienne Vasseur, 2 d\u00e9cembre, 16, 5000'
for width in (700, 1400):
    w.resize(width, 800); app.processEvents(); assert sheet()._sheet.width() <= sheet().width()
buttons()['Back to the dossier'].click(); app.processEvents()
assert sheet() is None and w.focusWidget() is opener()
opener().click(); w.navigate('MIS-01'); w.navigate('DOS-01'); assert sheet() is None
# The pictures of the application may be absent.
module.ITEMS = folder; w.navigate('DOS-01'); assert card() is None
""")


def test_each_paper_tells_only_what_is_known(path: Path) -> None:
    _window(path, _SETUP + r"""
def on(paper, **changes): return words(replace(papers, items=StartingItems(paper=paper), **changes))
name = '\u00c9tienne Vasseur'
assert on('paper-royal-aero-club') == ['2 December', '16', '5000', name]
assert on('paper-germany') == [name, '2. Dezember', '16']
assert on('paper-germany', date='May 1917') == [name, 'Mai', '17']
assert on('paper-belgium', number='') == [name, 'Rouen', '11 septembre', '94', '2 d\u00e9cembre', '16']
assert on('paper-usa', number='', date='Dec 1916') == [name, '11', 'September', '94', 'December', '16']
assert on('paper-rfc', rank='2nd Lieutenant') == ['5000', '2 December', '6', name, '2nd Lieutenant']
assert on('paper-rfc', number='', date='', rank='') == [name]
# A date that cannot be read, or of another century than the one printed, is not written.
assert on('paper-germany', date='in the spring') == on('paper-germany', date='2 Dec 1816') == [name]
later = FieldValue.known(datetime(1900, 2, 3))
assert on('paper-belgium', number='', date='', born=later, birth_place='') == [name, '3 f\u00e9vrier']
assert on('') == []
""")


def test_the_booklets_carry_the_photo_and_the_others_do_not(path: Path) -> None:
    _window(path, _SETUP + r"""
photo = QImage(200, 250, QImage.Format.Format_RGB32); photo.fill(QColor('#ff00ff')); data = QByteArray(); out = QBuffer(data)
out.open(QIODevice.OpenModeFlag.WriteOnly); photo.save(out, 'BMP')
def pink(paper, photo):
    sheet = paper_picture(replace(papers, items=StartingItems(paper=paper)), photo).toImage()
    return sum(sheet.pixelColor(x, y) == QColor('#ff00ff') for x in range(0, sheet.width(), 20) for y in range(0, sheet.height(), 20))
for paper in ('paper-belgium', 'paper-usa'):
    assert pink(paper, data.data()) > 100 and pink(paper, None) == pink(paper, b'no picture') == 0
assert pink('paper-france', data.data()) == 0
""")


def test_the_player_chooses_the_kingdom_of_a_german_pilot(path: Path) -> None:
    change(path, "UPDATE pilots SET nation = 'German', rank = 'Leutnant', squadron = 'Jasta 2' WHERE id = ?", OWNER)
    _window(path, _SETUP + r"""
def badge(): return live.papers(PilotId(OWNER)).items.badge
def kept(): return sqlite3.connect(path).execute('SELECT kingdom FROM pilot_papers').fetchall()
assert badge() == 'badge-prussia' and "Prussian pilot's badge" in said()
buttons()[WRITE].click(); choices = page().kingdoms; assert choices['Prussian'].isChecked()
choices['Bavarian'].click(); w.navigate('MIS-01'); w.navigate('DOS-01'); buttons()[WRITE].click()
assert page().kingdoms['Bavarian'].isChecked()  # What was chosen and not saved is not lost.
buttons()['Save'].click(); until(lambda: page() is None)
assert badge() == 'badge-bavaria' and kept() == [('Bavarian',)] and "Bavarian pilot's badge" in said()
# The choice stays after a transfer, and the other papers do not undo it.
db = sqlite3.connect(path); db.execute("UPDATE pilots SET squadron = 'Jasta 5'"); db.commit(); db.close()
w.navigate('DOS-01'); buttons()[WRITE].click(); page().biography.setPlainText('Mine'); buttons()['Save'].click()
until(lambda: page() is None); assert badge() == 'badge-bavaria'
buttons()[CHANGE].click(); page().kingdoms['Prussian'].click(); buttons()['Save'].click()
until(lambda: page() is None); assert badge() == 'badge-prussia' and kept() == [(None,)]
""")


def test_only_the_german_army_has_a_kingdom_to_choose(path: Path) -> None:
    change(path, "UPDATE pilot_papers SET kingdom = 'Bavarian'")
    _window(path, _SETUP + r"""
assert papers.kingdom == '' and papers.items.badge == 'badge-france'
buttons()[WRITE].click(); assert page().kingdoms == {}
""")


def test_a_long_text_stays_on_its_line(path: Path) -> None:
    _window(path, _SETUP + r"""
from PySide6.QtCore import QRect
def drawn(number):
    return paper_picture(replace(papers, number=number, items=StartingItems(paper='paper-royal-aero-club')), None).toImage()
after = QRect(436, 515, 400, 35)  # The words printed behind the number.
assert drawn('Number unknown, perhaps 12345 or 12346').copy(after) == drawn('').copy(after)
# Nor does it lose letters where each letter takes whole pixels, as Windows may draw them.
from PySide6.QtGui import QFont, QFontMetricsF
from woff.p0_desktop.items import fitted
for words_ in ('28 February', '1 September', 'Frederick Collishaw'):
    for mark in marks(replace(papers, holder=words_, date=words_ + ' 1916', items=StartingItems(paper='paper-royal-aero-club'))):
        font = QFont('Cutive Mono'); font.setBold(True); font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        assert fitted(mark, font) == mark.words and QFontMetricsF(font).horizontalAdvance(mark.words) <= mark.width, mark
""")
