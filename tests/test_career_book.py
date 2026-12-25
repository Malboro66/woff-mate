"""The career book: what a book holds, how it is saved and how the window offers it."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from career_database_support import OWNER, career_database, change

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
        capture_output=True, text=True, timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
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
window._ask_where = lambda name: ""
page().save.click()
assert page().place.note.startswith("The book could not be saved there.")
for choice in page().choices.values():
    choice.setChecked(False)
assert not page().save.isEnabled()
button("Back to reports").click()
assert page() is None and window.heading.text() == "Reports"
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
