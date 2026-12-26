"""The career book: what a book holds, how it is saved and how the window offers it."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from career_database_support import OWNER, career_database, change

pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parents[1]
_START = f"""
import sys
from pathlib import Path
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication, QPushButton
from woff.p0_desktop.book_pdf import Chapter, write_book
from woff.p0_desktop.career_book import CareerBookPage, book_facts, file_name, read_career
from woff.ui_contracts import PilotId
from woff_desktop import database_presentation
app = QApplication([])
database, folder = sys.argv[1], Path(sys.argv[2])
OWNER = {OWNER!r}
live = database_presentation(database, None)

def pages(path):
    document = QPdfDocument()
    assert document.load(str(path)) is QPdfDocument.Error.None_
    return [document.getAllText(number).text() for number in range(document.pageCount())]
"""


def _run(tmp_path: Path, code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", _START + code, str(tmp_path / "careers.db"), str(tmp_path)], cwd=ROOT,
        capture_output=True, text=True, timeout=120, env={"QT_QPA_PLATFORM": "offscreen", **os.environ})
    assert result.returncode == 0, result.stderr


def test_the_book_tells_the_career_in_order_with_the_chosen_chapters(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE diary_entries SET narrative = '1917-04-01\nThe dawn <b>was</b> quiet.' WHERE id = 'e-1'")
    change(path, "UPDATE missions SET notes = 'The whole report.' WHERE id = 'm-2'")
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert write_book(str(folder / "all.pdf"), career, frozenset(Chapter))
cover, *rest = pages(folder / "all.pdf")
assert "Fictional Aster" in cover and "1 Apr 1917 to 3 Apr 1917" in cover
told = " ".join(" ".join(rest).split())
order = ["Service record", "Missions and diary", "I joined the squadron.", "1 Apr 1917 at 06:30", "Dawn Patrol.",
         "The dawn <b>was</b> quiet.", "3 Apr 1917 at 05:10", "The whole report.", "3 Apr 1917 at 16:45",
         "The balloon came down.", "Claims", "Confirmed", "Waiting for an answer", "The career in figures"]
places = [told.index(one) for one in order]
assert places == sorted(places), told
assert "1917-04-01" not in told  # The heading states the day.
assert "In memoriam" not in told
assert write_book(str(folder / "some.pdf"), career, frozenset({Chapter.FLIGHTS}))
only = " ".join(pages(folder / "some.pdf"))
assert "The balloon came down." in only
assert not any(word in only for word in ("The whole report.", "Service record", "Claims", "figures"))
""")


def test_a_flight_stored_during_the_reading_is_in_the_book(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
import sqlite3
def store(number):
    db = sqlite3.connect(folder / "careers.db")
    db.execute("INSERT INTO missions (id, pilotId, date, time, missionType, aircraft) SELECT ?, pilotId, date, ?, "
               "missionType, aircraft FROM missions WHERE id = 'm-1'", (f"new-{number}", f"09:{number:02}"))
    db.commit(); db.close()
class Busy:
    left = 1
    def __getattr__(self, name): return getattr(live, name)
    def figures(self, owner):
        if self.left:
            self.left -= 1; store(self.left)
        return live.figures(owner)
source = Busy()
source.left = 2
career = read_career(source, PilotId(OWNER), whole=True)
assert len(career.missions) == career.figures.recorded == 5
class Corrected:
    asked = 0
    def __getattr__(self, name): return getattr(live, name)
    def mission_report(self, owner, mission):
        report = live.mission_report(owner, mission)
        self.asked += 1
        if self.asked == 1:  # The end of a long report arrives after its first part was read.
            db = sqlite3.connect(folder / "careers.db")
            db.execute("UPDATE missions SET notes = 'C.O. Report: the new text.'"); db.commit(); db.close()
        return report
career = read_career(Corrected(), PilotId(OWNER), whole=True)
assert len({report.paragraphs for report in career.reports.values()}) == 1, career.reports
source.left = 40
assert read_career(source, PilotId(OWNER), whole=True) is None  # Never two moments in one book.
""")


def test_a_failure_while_the_book_is_written_keeps_the_old_file_and_the_program(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from woff.p0_desktop import book_pdf
career = read_career(live, PilotId(OWNER), whole=True)
(folder / "book.pdf").write_text("old")
def fail(claims): raise RuntimeError("broken")
book_pdf._claims = fail
try:
    write_book(str(folder / "book.pdf"), career, frozenset({Chapter.COVER, Chapter.CLAIMS}))
except book_pdf.BookError:
    pass
else:
    raise AssertionError("the failure was not told apart from a folder that cannot be written")
assert (folder / "book.pdf").read_text() == "old"
""")


def test_a_pilot_who_died_has_the_memorial_as_the_last_page(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET status = 'Deceased' WHERE id = ?", OWNER)
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert write_book(str(folder / "book.pdf"), career, frozenset({Chapter.CLAIMS}))
assert "In memoriam" in pages(folder / "book.pdf")[-1]
""")


def test_a_heading_stays_with_the_text_or_the_table_that_it_announces(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from woff.p0_desktop import book_pdf
table = book_pdf._table((("Aircraft", 100),), [("Fictional Scout",)])
for lines in range(20, 45):
    for told in ("<p>Announced</p>", "<h6>Facts</h6><p>Announced</p>", table):
        document = book_pdf._document("<p>Line</p>" * lines + "<h2>Heading</h2>" + told)
        document.setPageSize(book_pdf._TEXT)
        book_pdf._keep_headings(document)
        height, block = document.pageSize().height(), document.begin()
        while block.text() != "Heading":
            block = block.next()
        page = [int(book_pdf._top_of_text(one) // height) for one in (block, book_pdf._follows(block))]
        assert page[0] == page[1], (lines, told)
# A short chapter does not leave its page without need.
document = book_pdf._document(f"<p>Line</p><h1>The career in figures</h1>{table}")
document.setPageSize(book_pdf._TEXT)
book_pdf._keep_headings(document)
assert document.pageCount() == 1
""")


def test_a_book_that_cannot_be_saved_leaves_the_old_file(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert not write_book(str(folder / "missing" / "book.pdf"), career, frozenset(Chapter))
assert not (folder / "missing").exists()
old = folder / "old.pdf"
old.write_text("old")
from PySide6.QtCore import QSaveFile
QSaveFile.commit = lambda file: file.cancelWriting() or False
assert not write_book(str(old), career, frozenset(Chapter))
assert old.read_text() == "old"
""")


def test_the_book_never_hides_what_is_missing(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET missions = 9 WHERE id = ?", OWNER)
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert write_book(str(folder / "book.pdf"), career, frozenset(Chapter))
told = " ".join(" ".join(pages(folder / "book.pdf")).split())
assert told.count("This record covers 3 of 9 missions.") == 2
# Medals have their own record, so they need no posting.
assert "No postings recorded." in told and "2 Apr 1917 Fictional Cross" in told, told
""")


def test_a_career_with_only_undated_missions_still_has_a_book(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE missions SET time = ''")
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert write_book(str(folder / "book.pdf"), career, frozenset({Chapter.FLIGHTS}))
assert "3 missions have no readable date" in " ".join(" ".join(pages(folder / "book.pdf")).split())
""")


def test_no_book_when_the_memorial_of_a_dead_pilot_cannot_be_read(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET status = 'Deceased' WHERE id = ?", OWNER)
    _run(tmp_path, """
assert read_career(live, PilotId(OWNER), whole=True) is not None
live.memorial = lambda career: None
assert read_career(live, PilotId(OWNER), whole=True) is None
""")


def test_a_long_career_is_told_once_without_gaps_between_its_parts(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from dataclasses import replace
from datetime import timedelta
from woff.ui_contracts import MissionId
career = read_career(live, PilotId(OWNER), whole=True)
first = career.missions[0]
def flight(number):
    on = replace(first.occurred_at, value=first.occurred_at.value + timedelta(days=number))
    return replace(first, mission_id=MissionId(f"f-{number}"), occurred_at=on)
many = replace(career, diary=(), reports={}, missions=tuple(flight(number) for number in range(200)))
assert write_book(str(folder / "book.pdf"), many, frozenset({Chapter.FLIGHTS}))
told = ["".join(page.split()) for page in pages(folder / "book.pdf")]  # The reader guesses the spaces.
counts = [page.count("at06:30") for page in told]
assert sum(counts) == 200, counts
assert max(counts) - min(counts[:-1]) <= 1, counts
# No date is left without the facts of its flight.
assert counts == [page.count("DawnPatrol.") for page in told]
""")


def test_a_memorial_with_many_medals_keeps_them_all_on_its_page(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET status = 'Deceased' WHERE id = ?", OWNER)
    for number in range(80):
        change(path, "INSERT INTO decorations (id, pilotId, name, date) VALUES (?, ?, ?, '1917-04-02')",
               f"x-{number}", OWNER, f"Order of the Very Long Fictional Name number {number:02}")
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=True)
assert write_book(str(folder / "book.pdf"), career, frozenset({Chapter.CLAIMS}))
last = pages(folder / "book.pdf")[-1]
assert all(f"{number:02}" in last for number in range(80))
""")


def test_the_file_is_named_after_the_pilot_without_unsafe_characters(tmp_path: Path) -> None:
    path = career_database(tmp_path)
    change(path, "UPDATE pilots SET name = 'A/B: \"Ace\" ..' WHERE id = ?", OWNER)
    _run(tmp_path, """
career = read_career(live, PilotId(OWNER), whole=False)
assert file_name(career) == "Career book, A B Ace.pdf", file_name(career)
assert dict(book_facts(career))["Contents"] == "3 missions, 3 diary entries, 2 claims"
""")


def test_the_window_keeps_the_choices_saves_the_book_and_says_what_happened(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from woff.p0_desktop.window import P0Window
window = P0Window(live=live)
window.show()
window.career.setCurrentIndex(window.career.findData(OWNER))
window.navigate("RPT-01")
def button(name):
    return next(one for one in window.page.findChildren(QPushButton) if one.text() == name)
def page():
    return window.page.findChild(CareerBookPage)
button("Make the career book").click()
assert window.heading.text() == "Career Book"
assert not page().choices[Chapter.REPORTS].isChecked()
page().choices[Chapter.COVER].click()
window.refresh()
assert not page().choices[Chapter.COVER].isChecked()
# The page may be drawn again while the system asks for the file.
def ask(name):
    window.refresh()
    return str(folder / name)
window._ask_where = ask
page().save.click()
saved = folder / "Career book, Fictional Aster.pdf"
assert "Service record" in pages(saved)[0]
assert page().place.note.startswith("Saved: ") and QApplication.overrideCursor() is None
window._ask_where = lambda name: str(folder / "missing" / name)
page().save.click()
assert page().place.note.startswith("The book could not be saved there.")
# The page may even fail to be read again meanwhile.
def fail(name):
    whole, live.claims_book = live.claims_book, lambda career: None
    window._redraw(speak=False)
    live.claims_book = whole
    return str(folder / name)
window._ask_where = fail
page().save.click()
assert page().place.note.startswith("Saved: ")
window._redraw(speak=False)
assert page().place.note.startswith("Saved: ") and page().choices
window._ask_where = lambda name: str(folder / "missing" / name)
page().save.click()
window._ask_where = lambda name: ""
page().save.click()
assert page().place.note.startswith("The book could not be saved there.")
for choice in page().choices.values():
    choice.setChecked(False)
assert not page().save.isEnabled()
button("Back to reports").click()
assert page() is None and window.heading.text() == "Reports"
""")


def test_a_failure_of_the_program_does_not_blame_the_folder(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from woff.p0_desktop import book_pdf
from woff.p0_desktop.window import P0Window
window = P0Window(live=live)
window.show()
window.career.setCurrentIndex(window.career.findData(OWNER))
window.navigate("RPT-01")
next(one for one in window.page.findChildren(QPushButton) if one.text() == "Make the career book").click()
def fail(claims): raise RuntimeError("broken")
book_pdf._claims = fail
window._ask_where = lambda name: str(folder / name)
page = window.page.findChild(CareerBookPage)
page.save.click()
note = page.place.note
assert note.startswith("WoFF Mate could not make this book") and "choose another folder" not in note, note
assert not list(folder.glob("*.pdf")) and QApplication.overrideCursor() is None
""")


def test_a_flight_that_lands_while_the_file_is_chosen_does_not_take_the_page(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
import sqlite3
from woff.p0_desktop.window import P0Window
window = P0Window(live=live)
window.show()
window.career.setCurrentIndex(window.career.findData(OWNER))
window.navigate("RPT-01")
window._open_book()
window._flights = live.flights()
window.isActiveWindow = lambda: False
def ask(name):
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO missions (id, pilotId, date, time, missionType, result)"
                           " VALUES ('m-9', ?, '1917-04-09', '06:00', 'Escort', 'Completed')", (OWNER,))
    connection.close()
    window.refresh()
    return str(folder / name)
window._ask_where = ask
window.page.findChild(CareerBookPage).save.click()
assert window.page.findChild(CareerBookPage).place.note.startswith("Saved: ")
""")


def test_nothing_is_saved_when_a_part_cannot_be_read(tmp_path: Path) -> None:
    career_database(tmp_path)
    _run(tmp_path, """
from woff.p0_desktop.window import P0Window
window = P0Window(live=live)
window.show()
window.career.setCurrentIndex(window.career.findData(OWNER))
window.navigate("RPT-01")
window._open_book()
live.mission_report = lambda career, mission: None
window._ask_where = lambda name: str(folder / name)
window.page.findChild(CareerBookPage).save.click()
assert not list(folder.glob("*.pdf"))
assert "no book was saved" in window.page.findChild(CareerBookPage).place.note
live.claims_book = lambda career: None
window.refresh()
assert window.page.findChild(CareerBookPage) is not None
assert not window.page.findChild(CareerBookPage).choices
""")
