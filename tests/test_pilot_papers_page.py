"""Birth, document and biography in the Pilot Dossier, over an invented career."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from career_database_support import HOMONYM, OWNER, career_database, change

from woff.career_queries import CareerQueries
from woff.career_views import PilotPapers
from woff.ui_contracts import PilotId

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET nation = 'French', rank = 'Sergent', birthDate = '1894-09-11', "
                 "birthPlace = 'Rouen', enlisted = '1917-03-20' WHERE id = ?", OWNER)
    return path


def _papers(path: Path) -> PilotPapers:
    found = CareerQueries(lambda: sqlite3.connect(path)).papers(PilotId(OWNER))
    assert found is not None
    return found


def test_the_papers_tell_the_birth_the_age_and_the_suggested_document(path: Path) -> None:
    papers = _papers(path)
    assert (papers.born.value, papers.birth_place, papers.age) == (
        datetime(1894, 9, 11, tzinfo=timezone.utc), "Rouen", 22)
    assert papers.document == "Military pilot's brevet" and papers.biography == ""
    assert papers.number == papers.suggested_number != "" and papers.date == papers.suggested_date != ""


def test_the_words_of_the_player_take_the_place_of_the_suggestion(path: Path) -> None:
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, '7000', NULL, 'Son of a watchmaker.')", OWNER)
    papers = _papers(path)
    assert (papers.number, papers.date, papers.biography) == ("7000", papers.suggested_date, "Son of a watchmaker.")
    change(path, "UPDATE pilot_papers SET number = ''")
    assert _papers(path).number == ""


@pytest.mark.parametrize(("day", "lowest", "highest"), [
    ("3 Jan 1915", 453, 700), ("1915-01-03", 453, 700), ("January 1915", 453, 700),
    ("Sept. 1916", 4500, 4700), ("Sept, 1916", 4500, 4700), ("15 Sept 1916", 4500, 4700)])
def test_the_suggested_number_follows_the_date_of_the_player(
        path: Path, day: str, lowest: int, highest: int) -> None:
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, NULL, ?, '')", OWNER, day)
    papers = _papers(path)
    assert papers.date == day and papers.number == papers.suggested_number
    assert lowest < int(papers.number) < highest


@pytest.mark.parametrize("day", ["in the spring", "3 Jan 1905", "31 Feb 1916"])
def test_a_date_without_a_known_number_gets_none(path: Path, day: str) -> None:
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, NULL, ?, '')", OWNER, day)
    assert _papers(path).number == ""


def test_without_a_date_the_suggested_number_stays(path: Path) -> None:
    suggested = _papers(path).number
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, NULL, '', '')", OWNER)
    assert (_papers(path).number, _papers(path).date) == (suggested, "")


def test_a_promotion_does_not_change_the_document(path: Path) -> None:
    change(path, "UPDATE pilots SET nation = 'RFC', rank = 'Sergeant' WHERE id = ?", OWNER)
    record = ("INSERT INTO dossier_records (id, pilotId, campaign_date, content_digest, missions, status, rank) "
              "VALUES (?, ?, ?, 'digest', 1, 'Active', ?)")
    change(path, record, "r-1", OWNER, "1917-03-21", "Sergeant")
    before = _papers(path)
    change(path, record, "r-2", OWNER, "1917-04-02", "2nd Lieutenant")
    change(path, "UPDATE pilots SET rank = '2nd Lieutenant' WHERE id = ?", OWNER)
    after = _papers(path)
    assert (after.rank_now, after.insignia) == ("2nd Lieutenant", "rfc-2nd-lieutenant")
    assert replace(after, rank_now=before.rank_now, insignia=before.insignia) == before
    assert before.document == "RFC flying certificate"


def test_what_is_not_known_is_left_out(path: Path) -> None:
    change(path, "UPDATE pilots SET nation = 'Atlantis', birthDate = 'x', birthPlace = NULL, enlisted = '' WHERE id = ?",
           OWNER)
    papers = _papers(path)
    assert papers.born.value is None and papers.age is None and papers.birth_place == ""
    assert (papers.document, papers.number, papers.date) == ("Pilot's certificate", "", "")


def test_a_database_without_the_table_still_opens(path: Path) -> None:
    change(path, "DROP TABLE pilot_papers")
    assert _papers(path).biography == ""


_START = f"""
import sqlite3, sys, time
from concurrent.futures import Future
from pathlib import Path
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPlainTextEdit, QPushButton
from woff.p0_desktop.book_pdf import Chapter, write_book
from woff.p0_desktop.career_book import CareerBookPage, read_career
from woff.p0_desktop.papers import PapersPage
from woff.p0_desktop.window import P0Window
from woff.story_service import StoryService
from woff.ui_contracts import PilotId
from woff_desktop import database_presentation
app = QApplication([])
path, folder = sys.argv[1], Path(sys.argv[2])
OWNER, HOMONYM = {OWNER!r}, {HOMONYM!r}
live, service = database_presentation(path, None), StoryService(path)
w = P0Window(live=live, story_actions=service); w.show()
""" + """
WRITE, CHANGE = 'Write a biography or change the papers', "Change the pilot's papers"
def said():
    app.processEvents(); app.processEvents()
    return [l.text() for l in w.page.findChildren(QLabel) if l.isVisibleTo(w) and l.text()]
def buttons(): app.processEvents(); return {b.text(): b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)}
def page(): return w.page.findChild(PapersPage)
def until(done):
    end = time.monotonic() + 20
    while not done(): app.processEvents(); time.sleep(.005); assert time.monotonic() < end
def stored():
    db = sqlite3.connect(path); found = db.execute('SELECT pilotId, number, date, biography FROM pilot_papers').fetchall(); db.close(); return found
w.navigate('DOS-01')
"""


def _window(path: Path, script: str) -> None:
    pytest.importorskip("PySide6")
    done = subprocess.run(
        [sys.executable, "-c", _START + script + "\nservice.close()\n", str(path), str(path.parent)], cwd=ROOT,
        capture_output=True, text=True, timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_player_writes_the_biography_and_reads_it_in_the_dossier(path: Path) -> None:
    _window(path, r"""
w.resize(680, 700); said(); assert w.page.width() <= w.scroll_area.viewport().width()  # The long link fits too.
w.resize(1280, 900); shown = said()
assert {'Born', '11 Sep 1894, in Rouen', '22 years old', "Military pilot's brevet"} <= set(shown), shown
number = live.papers(PilotId(OWNER)).number
assert f'No. {number}' in shown and 'Biography' not in shown and CHANGE not in buttons()
buttons()[WRITE].click()
assert "The pilot's papers" in said() and w.heading.text() == 'Pilot Dossier'
assert page().number.text() == number and app.focusWidget() is page().biography
page().biography.setPlainText('Primeira <b>linha</b>.\n\nSegunda.')
buttons()['Save'].click()
until(lambda: page() is None)
assert stored() == [(OWNER, None, None, 'Primeira <b>linha</b>.\n\nSegunda.')], stored()
shown = said()
assert ['Biography', 'Primeira <b>linha</b>.', 'Segunda.'] == shown[(at := shown.index('Biography')):at + 3], shown
assert w.focusWidget() is buttons()[CHANGE]
w.resize(680, 700); said(); assert w.scroll_area.horizontalScrollBar().maximum() == 0 and w.page.width() <= w.scroll_area.viewport().width()
# An empty number leaves the word, and without a date too the paper leaves the dossier.
buttons()[CHANGE].click(); page().number.clear(); buttons()['Save'].click(); until(lambda: page() is None)
assert 'Granted' in said() and f'No. {number}' not in said()
buttons()[CHANGE].click(); page().date.clear(); page().biography.clear()
buttons()['Save'].click(); until(lambda: page() is None)
assert "Military pilot's brevet" not in said() and 'Biography' not in said() and WRITE in buttons()
""")


def test_what_is_being_written_is_not_lost(path: Path) -> None:
    _window(path, r"""
buttons()[WRITE].click(); page().biography.setPlainText('Half a life'); editor = page().biography
db = sqlite3.connect(path); db.execute("UPDATE pilots SET missions = 9"); db.commit(); db.close()
assert live.read_careers(); w.refresh(); app.processEvents()
assert page() is not None and page().biography is editor  # New flights do not disturb the writer.
w.navigate('MIS-01'); w.navigate('DOS-01'); assert page() is None
buttons()[WRITE].click(); assert page().biography.toPlainText() == 'Half a life'
# Another pilot has papers of his own.
w.career.setCurrentIndex(w.career.findData(HOMONYM)); w.navigate('DOS-01'); buttons()[WRITE].click()
assert page().biography.toPlainText() == ''
w.career.setCurrentIndex(w.career.findData(OWNER)); w.navigate('DOS-01'); buttons()[WRITE].click()
assert page().biography.toPlainText() == 'Half a life'
buttons()['Cancel'].click(); assert page() is None and w.focusWidget() is buttons()[WRITE] and stored() == []
buttons()[WRITE].click(); assert page().biography.toPlainText() == ''
""")


def test_a_failure_keeps_the_words_on_the_page(path: Path) -> None:
    _window(path, r"""
answers = []
def later(*words): answers.append(Future()); return answers[-1]
service.keep_papers = later
failure = 'Your words were not kept. Nothing was changed. Try to save again.'
buttons()[WRITE].click(); page().biography.setPlainText('Mine'); buttons()['Save'].click()
assert not buttons()['Saving\u2026'].isEnabled() and page().biography.isReadOnly()
answers[-1].set_result(False); until(lambda: failure in said())
assert page().biography.toPlainText() == 'Mine' and buttons()['Save'].isEnabled()
# An answer that came on another page waits for the writer.
buttons()['Save'].click(); assert failure not in said(); w.navigate('MIS-01'); answers[-1].set_exception(OSError())
until(lambda: not w._answered.isActive()); w.navigate('DOS-01'); buttons()[WRITE].click()
assert failure in said() and page().biography.toPlainText() == 'Mine'
buttons()['Cancel'].click(); buttons()[WRITE].click(); page().biography.setPlainText('Mine again')
w.navigate('MIS-01'); w.navigate('DOS-01'); buttons()[WRITE].click(); assert failure not in said()
buttons()['Save'].click()
# Giving up on another pilot does not lose this answer.
w.career.setCurrentIndex(w.career.findData(HOMONYM)); w.navigate('DOS-01'); buttons()[WRITE].click()
buttons()['Cancel'].click(); w.navigate('SQD-01'); answers[-1].set_result(True)
until(lambda: not w._drafts); assert w.destination == 'SQD-01' and not w._answered.isActive()
""")


def test_a_failure_is_told_wherever_the_player_is(path: Path) -> None:
    _window(path, r"""
answers = []
def later(*words): answers.append(Future()); return answers[-1]
service.keep_papers = later
told = 'What you wrote about Fictional Aster (WoFF Pilot 4) was not kept. Open his papers in the Pilot Dossier and save again.'
buttons()[WRITE].click(); page().biography.setPlainText('Mine'); buttons()['Save'].click(); w.navigate('MIS-01')
answers[-1].set_result(False); until(lambda: told in said())
w.navigate('DOS-01'); assert told in said()
# Another pilot whose papers are kept does not hide it.
w.career.setCurrentIndex(w.career.findData(HOMONYM)); w.navigate('DOS-01'); assert told in said()
buttons()[WRITE].click(); page().biography.setPlainText('His'); buttons()['Save'].click()
answers[-1].set_result(True); until(lambda: page() is None)
w.career.setCurrentIndex(w.career.findData(OWNER)); w.navigate('DOS-01'); assert told in said()
buttons()[WRITE].click(); shown = said()
assert page().biography.toPlainText() == 'Mine' and told not in shown and any('not kept' in t for t in shown)
buttons()['Save'].click(); answers[-1].set_result(True); until(lambda: page() is None); assert told not in said()
""")


def test_the_page_of_another_pilot_tells_what_came_of_the_save(path: Path) -> None:
    _window(path, r"""
answers = []
def later(*words): answers.append(Future()); return answers[-1]
service.keep_papers = later
def leave_saving_and_write_about_the_other():
    w.career.setCurrentIndex(w.career.findData(OWNER)); w.navigate('DOS-01'); buttons()[WRITE].click()
    page().biography.setPlainText('Mine'); buttons()['Save'].click()
    w.career.setCurrentIndex(w.career.findData(HOMONYM)); w.navigate('DOS-01'); buttons()[WRITE].click()
    page().biography.setPlainText('His'); buttons()['Save'].click(); assert busy in said()
    return page().biography
busy = 'The papers of another pilot are still being saved. Try again in a moment.'
told = 'What you wrote about Fictional Aster (WoFF Pilot 4) was not kept. Open his papers in the Pilot Dossier and save again.'
editor = leave_saving_and_write_about_the_other(); answers[-1].set_result(False); until(lambda: told in said())
assert page().biography is editor and editor.toPlainText() == 'His' and busy not in said()
editor = leave_saving_and_write_about_the_other(); answers[-1].set_result(True); until(lambda: busy not in said())
assert page().biography is editor and told not in said()
""")


def test_a_save_from_the_keyboard_keeps_the_focus_on_the_page(path: Path) -> None:
    _window(path, r"""
answers = []
def later(*words): answers.append(Future()); return answers[-1]
service.keep_papers = later
buttons()[WRITE].click(); save = buttons()['Save']; save.setFocus(); save.click()
assert page().isAncestorOf(w.focusWidget())
answers[-1].set_result(False); until(lambda: 'Save' in buttons()); assert page().isAncestorOf(w.focusWidget())
""")


def test_a_draft_does_not_turn_an_old_suggestion_into_the_word_of_the_player(path: Path) -> None:
    _window(path, r"""
buttons()[WRITE].click(); page().biography.setPlainText('Mine'); w.navigate('MIS-01')
db = sqlite3.connect(path); db.execute("UPDATE pilots SET enlisted = '1917-08-20'"); db.commit(); db.close()
w.navigate('DOS-01'); buttons()[WRITE].click()
assert page().number.text() == live.papers(PilotId(OWNER)).suggested_number
buttons()['Save'].click(); until(lambda: page() is None); assert stored() == [(OWNER, None, None, 'Mine')]
""")


def test_a_biography_written_while_the_book_is_open_goes_in_the_book(path: Path) -> None:
    _window(path, r"""
w.navigate('RPT-01'); buttons()['Make the career book'].click(); book = lambda: w.page.findChild(CareerBookPage)
for choice in book().choices.values(): choice.setChecked(False)
assert not book().save.isEnabled()  # Nothing that is on offer was chosen.
next(iter(book().choices.values())).setChecked(True)
db = sqlite3.connect(path); db.execute("INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, NULL, NULL, 'New')", (OWNER,)); db.commit(); db.close()
w.refresh(); app.processEvents(); assert book().choices[Chapter.BIOGRAPHY].isChecked()
""")


def test_a_window_that_cannot_write_shows_the_papers_and_offers_no_change(path: Path) -> None:
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, '7000', 'May 1917', 'Son of a watchmaker.')", OWNER)
    _window(path, r"""
w.close(); w = P0Window(live=live); w.show(); w.navigate('DOS-01')
assert {'No. 7000', 'May 1917', 'Son of a watchmaker.'} <= set(said())
assert WRITE not in buttons() and CHANGE not in buttons()
""")


def test_a_pilot_who_has_not_flown_can_have_a_biography(path: Path) -> None:
    change(path, "UPDATE pilots SET missions = 0")
    for table in ("victories", "diary_entries", "missions", "decorations"):
        change(path, f"DELETE FROM {table}")
    _window(path, r"""
buttons()[WRITE].click(); page().biography.setPlainText('New here.'); buttons()['Save'].click()
until(lambda: page() is None); assert 'New here.' in said()
""")


def test_the_career_book_holds_the_biography(path: Path) -> None:
    change(path, "INSERT INTO pilot_papers (pilotId, number, date, biography) VALUES (?, NULL, NULL, 'Son of a <b>watchmaker</b>.')", OWNER)
    _window(path, r"""
def book(name, chapters):
    assert write_book(str(folder / name), read_career(live, PilotId(OWNER), whole=True), chapters)
    document = QPdfDocument(); document.load(str(folder / name))
    return ' '.join(' '.join(document.getAllText(n).text() for n in range(document.pageCount())).split())
told = book('all.pdf', frozenset(Chapter))
assert told.index('Biography Son of a <b>watchmaker</b>.') < told.index('Service record'), told
assert 'watchmaker' not in book('some.pdf', frozenset(Chapter) - {Chapter.BIOGRAPHY})
def offered(): return {c.text() for c in w.page.findChild(CareerBookPage).choices.values() if c.isVisibleTo(w)}
w.navigate('RPT-01'); buttons()['Make the career book'].click(); assert 'Biography' in offered()
db = sqlite3.connect(path); db.execute('DELETE FROM pilot_papers'); db.commit(); db.close()
w.navigate('RPT-01'); buttons()['Make the career book'].click(); assert 'Biography' not in offered()
assert 'Biography' not in book('none.pdf', frozenset(Chapter))
""")
