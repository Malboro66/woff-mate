"""The squadron story on the screens of the career window, over an invented career."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="Optional toolkit unavailable")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["SystemRoot"], "Fonts"))

# One window over the files of a game, with the real service behind its two buttons.
START = '''
import re, sqlite3, sys, time
from dataclasses import replace
from datetime import date
from pathlib import Path
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QScrollBar, QWidget
from woff.career_views import *
from woff.p0_desktop.story import *
from woff.p0_desktop.squadron import SquadronRoster
from woff.p0_desktop.story_text import FOOTNOTE, TOWARD_NOTE, SCALES
from woff.p0_desktop.window import P0Window
from woff.rpg_import import RpgImport
from woff.story_service import StoryService
from woff.tests.test_rpg_import import A, B, FLIGHTS, SHOT, Game, flight, member
from woff.ui_contracts import PilotId
from woff_desktop import database_presentation
app = QApplication([])
game = Game(Path(sys.argv[1])); game.dossier(0, member(A), member(B)); path = game.database_path
source = database_presentation(path, None)
class Service(StoryService): pass
actions = Service(path, lambda db: RpgImport(db, game.draw, lambda: game.clock))
w = P0Window(live=source, story_actions=actions); w.show()
def said(part=None):
    app.processEvents()
    return [l.text() for l in (part or w.page).findChildren(QLabel) if l.isVisibleTo(w) and l.text()]
def buttons(): app.processEvents(); return [b.text() for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w)]
def press(caption):
    app.processEvents()
    next(b for b in w.page.findChildren(QPushButton) if b.isVisibleTo(w) and caption in b.text()).click(); app.processEvents()
def until(done):
    end = time.monotonic() + 20
    while not done(): app.processEvents(); time.sleep(.005); assert time.monotonic() < end
def refresh(): assert source.read_careers(); w.refresh(); app.processEvents()
def cards(kind=RuledCard): app.processEvents(); return [c for c in w.page.findChildren(kind) if c.isVisibleTo(w)]
def focused(): one = w.focusWidget(); return one.accessibleName() or one.text()
career = w.active_career_id
def worlds():
    with sqlite3.connect(path) as db: return db.execute('SELECT COUNT(*) FROM rpg_worlds').fetchone()[0]
'''

ONLY_DRAWS = '''
from woff import rpg_encounters
rpg_encounters.EVERYDAY_AFTER_SILENCE = rpg_encounters.EVERYDAY_BELOW
'''


def _window(tmp_path: Path, script: str) -> None:
    done = subprocess.run(
        [sys.executable, "-c", START + script, str(tmp_path)], cwd=ROOT, capture_output=True, text=True,
        timeout=120, env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT)})
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_story_begins_only_with_the_press_and_says_what_came_of_it(tmp_path: Path) -> None:
    _window(tmp_path, '''
assert 'read-only' not in w.windowTitle()
[card] = cards(); assert card.accessibleName() == 'Begin the squadron story'
text = ' '.join(said(card))
assert 'After 1 Sep 1916,' in text and 'Once begun, the story stays with this career.' in text
assert FOOTNOTE not in text  # It speaks of the story itself.
# Closed by the player, it does not return by itself; the dossier keeps a link.
press('Not now'); assert not cards(), said(); assert focused() == 'Operations page heading'
w.navigate('DOS-01'); assert 'Begin the squadron story' in buttons() and not cards(ChoiceCard)
press('Begin the squadron story'); assert cards(ChoiceCard) and worlds() == 0
again = P0Window(live=source, story_actions=Service(path)); again.show(); app.processEvents()
assert not again.page.findChildren(RuledCard); again.close()
# A failure keeps the card, with the focus on what happened.
whole = RpgImport.activate
def fails(self, *_): time.sleep(.3); raise sqlite3.OperationalError('injected')  # The wait can be seen.
RpgImport.activate = fails
press('Begin the story'); assert 'Beginning\\u2026' in buttons()
assert not any(b.isEnabled() for c in cards(ChoiceCard) for b in c.findChildren(QPushButton))
failure = 'The story did not begin. Your records were not changed.'
until(lambda: failure in said()); assert focused() == failure and worlds() == 0
# Read or not, an answer that came on another page waits for the reader.
w.navigate('SQD-01'); w.navigate('DOS-01'); assert failure not in said()
press('Begin the squadron story'); press('Begin the story'); w.navigate('SQD-01')
until(lambda: w._work[career].worked is not None); assert not cards()
w.navigate('DOS-01'); assert failure in said()
RpgImport.activate = whole
press('Begin the story'); done = 'The story has begun. Missions after 1 Sep 1916 will count.'
until(lambda: done in said()); assert focused() == done and worlds() == 1
assert not cards(ChoiceCard)
w.navigate('OPR-01'); w.navigate('DOS-01'); assert done not in said()
[card] = cards(DossierStoryCard); assert said(card).count(FOOTNOTE) == 1
w.navigate('OPR-01'); [card] = cards(); assert card.accessibleName() == 'How you are bearing up'  # Nothing was flown yet.
''')


def test_without_the_story_the_window_only_offers_it(tmp_path: Path) -> None:
    _window(tmp_path, '''
def screen(window, name):
    window.navigate(name); app.processEvents()
    return [l.text() for l in window.page.findChildren(QLabel) if not isinstance(l.window(), RuledCard)]
plain = P0Window(live=source); plain.show()  # The window that cannot write offers nothing.
assert 'read-only' in plain.windowTitle()
for name in ('OPR-01', 'DOS-01', 'SQD-01'):
    offered = {t for c in (w.navigate(name) or cards()) for t in said(c)}
    assert [t for t in screen(w, name) if t not in offered] == screen(plain, name), name
    assert not plain.page.findChildren(RuledCard)
w.navigate('SQD-01'); assert not cards() and 'Toward you' not in said() and TOWARD_NOTE not in said()
kinds = {StoryState.NO_DATE: 'The squadron story can begin after WoFF Mate reads a campaign date for this pilot.',
         StoryState.ENDED_BEFORE: None}
for state, sentence in kinds.items():
    source.story = lambda career, state=state: CareerStory(career, state)
    for name in ('OPR-01', 'DOS-01', 'SQD-01'):
        w.navigate(name)
        assert [t for c in cards() for t in said(c)] == ([sentence] if sentence and name == 'DOS-01' else []), name
# A story of another career is never drawn.
source.story = lambda career: CareerStory(PilotId('another'), StoryState.CAN_BEGIN, date(1917, 1, 1))
w.navigate('OPR-01'); assert not cards()
''')


def test_a_flight_changes_the_three_screens(tmp_path: Path) -> None:
    _window(tmp_path, '''
actions.begin(career.value).result(20)
game.log(*FLIGHTS); refresh()
[card] = cards(SinceCard); text = said(card)
assert text[0] == 'Since your last flight' and text.count(FOOTNOTE) == 1
assert text[text.index('Your nerves are uneasy') + 1] == 'You were shot down on 4 Sep 1916. Before, you were calm.'
press('See how you are bearing up'); assert w.destination == 'DOS-01'
[card] = cards(DossierStoryCard)
scales = {s.accessibleName(): s for s in card.findChildren(Scale)}
assert 'Nerves: Uneasy. Second of four, from Calm to Overwrought.' in scales and len(scales) == 3
assert 'You were shot down on 4 Sep 1916.' in said(card) and 'What you are known for' not in said(card)
# The squadron: what each one thinks, and pages that open and close on the same name.
w.navigate('SQD-01'); text = said()
assert TOWARD_NOTE in text and any(line.startswith('Toward you: ') for line in text)
roster, = w.page.findChildren(SquadronRoster); crew, = cards(GroundCrewCard)
assert len(roster.companions) == 2 and len(crew.names) == 2
origins = [t for t in said(crew) if 'created by WoFF Mate' in t]
assert origins == ['Your mechanic, created by WoFF Mate', 'Squadron adjutant, created by WoFF Mate']
people = {b.text() for b in crew.names.values()}
assert not people & {b.text() for b in roster.companions.values()} and not people & set(said(roster))
press('Alex Able'); page, = w.page.findChildren(CompanionPage)
assert app.focusWidget() is page and w.page.findChildren(SquadronRoster) == []
text = said(page); assert text.count(FOOTNOTE) == 1 and 'The day you were shot down' in text
assert text[text.index('The day you were shot down') + 1] == '4 Sep 1916'
press('Back to the squadron'); assert focused() == 'Page of Alex Able'
name = next(b.text() for b in cards(GroundCrewCard)[0].names.values()); press(name)
page, = w.page.findChildren(CompanionPage); assert 'Your mechanic, created by WoFF Mate' in said(page)
assert said(page).count(FOOTNOTE) == 1
press('Back to the squadron'); assert focused().startswith(f'Page of {name}')
# Killed: no word in the list, and a page that says until when. The end of the career ends the condition.
game.dossier(10, member(A), member(B, 'Killed')); refresh(); w.navigate('SQD-01')
story = source.story(career); blair = next(c for c in story.companions if c.dead)
roster, = w.page.findChildren(SquadronRoster); assert blair.person in roster.companions
assert len([l for l in roster.findChildren(QLabel) if l.accessibleName().startswith('Toward you: ')]) == 1
press('Blair Baker'); text = said(); assert 'Toward you, until 11 Sep 1916' in text
assert not any('You know' in t or 'remembers' in t for t in text)
game.dossier(12, member(A), status='Killed'); refresh()
w.navigate('OPR-01'); assert not cards()
w.navigate('DOS-01'); assert not cards()  # He was known for nothing.
''')


# Every part that the rules can give, with nothing calculated.
RICH = '''
actions.begin(career.value).result(20); game.log(*FLIGHTS); refresh()
whole = source.story(career); o = whole.owner; when = date(1917, 4, 13)
def cause(kind, up=True, **more): return StoryCause(kind, up, more.pop('on', when), **more)
crew = [c for c in whole.companions if c.fictional]; real = [c for c in whole.companions if not c.fictional]
changes = [StoryChange(o, StorySubject.TRAIT, '', 'Ace', cause('trait gained', trait='Ace')),
           StoryChange(o, StorySubject.TRAIT, 'Braggart', ''),
           StoryChange(o, StorySubject.STRESS, 'Calm', 'Strained', cause('shot down')),
           StoryChange(o, StorySubject.REGARD, 'Neutral', 'Friendly', cause('pilot shot down'), real[0].person),
           StoryChange(o, StorySubject.REGARD, 'Neutral', 'Cold', cause('recovery', False), crew[0].person)]
friendly = StoryBand('Friendly', (cause('companion killed', person='Edward Marsh'), cause('pilot shot down'),
                                  cause('trait', trait='Ace', held=True)))
cold = StoryBand('Cold', (cause('trait', False, trait='Braggart'), cause('invented kind', False)))
def tell(count=5, **more):
    story = replace(whole, changes=tuple(changes[:count]),
                    traits=tuple(HeldTrait(o, t, when) for t in ('Veteran', 'Ace', 'Hardened')),
                    companions=(replace(real[0], name='Alex Able', regard=friendly, descriptors=('Reserved', 'Methodical')),
                                replace(real[1], name='Alex Able', regard=cold), *crew))
    source.story = lambda career: replace(story, **more)
'''


def test_the_changes_are_three_and_the_rest_on_request(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
for count, more in ((0, None), (3, None), (4, 'See 1 more change'), (5, 'See 2 more changes')):
    tell(count); w.navigate('OPR-01')
    assert bool(cards(SinceCard)) == bool(count)
    assert [b for b in buttons() if b.startswith('See ') and 'more' in b] == ([more] if more else [])
text = said(cards(SinceCard)[0])
assert 'Reputation lost: Braggart' in text and 'New reputation: Ace' in text and not any('Alex' in b for b in buttons())
press('See 2 more changes'); assert cards(SinceCard)[0].hasFocus()
text = said(cards(SinceCard)[0]); assert 'Your mechanic, created by WoFF Mate' in text
assert 'This changed with time. Before, he was neutral toward you.' in text
press('Alex Able is friendly now'); assert w.destination == 'SQD-01'
text = said(w.page.findChildren(CompanionPage)[0])
assert 'Reserved and methodical.' in text and 'Why he is friendly' in text
assert text[text.index('Why he is friendly') + 1:][:3] == [
    'You both lost Edward Marsh.', 'You were shot down and survived.', 'Your reputation counts with him: Ace.']
# Two companions of one name: each keeps his own regard. A kind without a sentence is left out.
w._open_companion(real[1].person); text = said(w.page.findChildren(CompanionPage)[0])
assert text[text.index('Why he is cold') + 1] == 'Your past reputation still weighs: Braggart.'
assert not any('invented' in t for t in text)
w.navigate('SQD-01'); roster, = w.page.findChildren(SquadronRoster)
words = [l.text() for l in roster.findChildren(QLabel) if l.accessibleName().startswith('Toward you: ')]
assert words == ['Toward you: Friendly', 'Toward you: Cold']
# After the end of the career the reputation stays.
tell(0, condition=None, state=StoryState.ENDED); w.navigate('DOS-01')
text = said(cards(DossierStoryCard)[0]); assert text[0] == 'What you were known for' and 'Ace' in text
assert not cards(DossierStoryCard)[0].findChildren(Scale)
''')


def test_no_number_of_the_simulation_and_no_horizontal_scrolling(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
tell()
def spoken():
    parts = [w.page, *w.page.findChildren(QWidget)]
    return [t for p in parts for t in (getattr(p, 'text', str)(), p.accessibleName(), p.accessibleDescription(), p.toolTip()) if t]
for size in ((1440, 900), (1056, 700), (680, 520)):
    w.resize(*size)
    for name in ('OPR-01', 'DOS-01', 'SQD-01', real[0].person, crew[0].person):
        w._open_companion(name) if name not in ('OPR-01', 'DOS-01', 'SQD-01') else w.navigate(name)
        if name == 'OPR-01': press('See 2 more changes')
        app.processEvents(); assert w.scroll_area.horizontalScrollBar().maximum() == 0, (size, name)
        for card in cards():
            for part in (card, *card.findChildren(QWidget)):
                for t in (getattr(part, 'text', str)(), part.accessibleName(), part.toolTip()):
                    t = re.sub(r'\\b\\d{1,2} [A-Z][a-z]{2} \\d{4}|^\\d+ flights since|^See \\d+ more|for (15|30) days', '', t or '')
                    assert not re.search(r'\\d', t), t
            for label in card.findChildren(RuledText):  # On the lines, and never cut.
                if label.isVisibleTo(w): assert label.height() % 28 == 0 and label.width() >= label.minimumSizeHint().width()
        # Whatever stands on the paper keeps the distance of its lines.
        for card in cards():
            for label in card.findChildren(RuledText):
                if label.isVisibleTo(w) and not card.findChildren(ChoiceCard):
                    top = label.mapTo(card, label.rect().topLeft()).y(); assert (top - 24) % 28 == 0, (name, size, label.text(), top)
w.resize(1440, 900)
# Exactly one word is marked in each scale, in the fixed order.
for state, words in SCALES.items():
    for word in words:
        scale = Scale('State', words, word); assert scale.words == words and scale.words.count(scale.current) == 1
        for width in (60, 150, 600): assert [p[0] for p in scale.places(width)] == list(words)
''')


def test_a_story_that_cannot_be_read_leaves_the_records(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
good = source.story
source.story = lambda career: CareerStory(career, StoryState.UNREADABLE)
line = 'The squadron story could not be read. Your records were not changed.'
for name, record in (('OPR-01', 'Latest mission'), ('DOS-01', 'Career identity'), ('SQD-01', 'In your career')):
    w.navigate(name); text = said(); assert text.count(line) == 1 and record in text and 'Try again' in buttons()
source.story = good; w.navigate('OPR-01'); source.story = lambda career: CareerStory(career, StoryState.UNREADABLE)
w.navigate('OPR-01'); source.story = good; press('Try again'); assert cards(SinceCard) and line not in said()
''')


def test_newer_rules_are_offered_and_can_be_refused(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
answers = []
def use(self, career, names):
    from concurrent.futures import Future
    answers.append(Future()); return answers[-1]
Service.use_new_rules = use
new = ('From now on, the squadron has spirits of its own. Losses lower them, victories raise them, '
       'and some of what you say to the men counts too.')
tell(0, state=StoryState.NEWER_RULES, gains=('squadron',)); w.navigate('OPR-01')
assert new in said(cards(ChoiceCard)[0]) and not any('Others mourn him' in t for t in said(cards(ChoiceCard)[0]))
tell(0, state=StoryState.NEWER_RULES, gains=('grief', 'squadron')); w.navigate('SQD-01'); w.navigate('OPR-01')
[card] = cards(ChoiceCard); assert new in said(card); assert card.accessibleName() == 'The squadron story has new rules'
assert ('From now on, losing a companion who was close to you weighs on you for longer. '
        'Others mourn him too, and may come to talk to you about him.') in said(card)
press('Use the new rules'); assert len(answers) == 1 and 'Changing\\u2026' in buttons()
w.navigate('SQD-01'); w.navigate('OPR-01'); assert 'Changing\\u2026' in buttons()  # Still in progress.
answers[0].set_result(False); failure = 'The rules were not changed. Your story is as it was.'
until(lambda: failure in said()); assert focused() == failure
press('Keep the current rules'); assert not cards(ChoiceCard)
w.navigate('DOS-01'); press('Use the new story rules'); press('Use the new rules')
tell(0); answers[1].set_result(True); done = 'Your story now uses the new rules.'
until(lambda: done in said()); assert focused() == done
''')


def test_an_encounter_from_the_card_to_the_reply(tmp_path: Path) -> None:
    _window(tmp_path, ONLY_DRAWS + '''
actions.begin(career.value).result(20); game.log(*FLIGHTS); refresh()
[card] = cards(WaitingCard); encounter, = source.story(career).encounters
assert card.accessibleName() == f'How you are bearing up. {encounter.name} wants a word' and said(card).count(FOOTNOTE) == 1
assert 'Your mechanic, created by WoFF Mate' in said(card)
press('Hear him'); page, = w.page.findChildren(EncounterPage); assert w.focusWidget() is page
text = said(page); assert text.count(FOOTNOTE) == 1 and 'Your mechanic, created by WoFF Mate' in text
assert any(t.startswith('\\u201cI have a machine to make ready for you') for t in text) and len(page.answers) == 3
# Leaving without an answer changes nothing, and he still waits.
press('Not now'); assert cards(WaitingCard) and focused() == 'Operations page heading'
# From the page of the man himself too, and a refresh keeps the page.
w._open_companion(encounter.person); press('Hear him'); assert w.page.findChildren(EncounterPage)
game.log(*FLIGHTS, flight(5)); refresh(); page, = w.page.findChildren(EncounterPage)
# An answer that was not kept can be given again.
whole = RpgImport.answer
def fails(self, *_): raise sqlite3.OperationalError('injected')
RpgImport.answer = fails; page.answers[1].click(); app.processEvents()
page, = w.page.findChildren(EncounterPage); assert not any(b.isEnabled() for b in page.answers)
failure = 'Your answer was not kept. Your records were not changed.'
until(lambda: failure in said()); assert focused() == failure
RpgImport.answer = whole; page, = w.page.findChildren(EncounterPage); page.answers[1].click()
until(lambda: any('let you down' in t for t in said())); assert 'let you down' in focused()
assert failure not in said() and '\\u201cI trust your work.\\u201d' in said()
press('Go on'); assert not w.page.findChildren(EncounterPage)
w.navigate('OPR-01'); assert not any(card.buttons for card in cards(WaitingCard))
# His origin goes with his name in the causes too.
from woff.p0_desktop.story_text import condition_sentence
assert condition_sentence(StoryCause('encounter', True, date(1916, 9, 2), 'Tom Birch', role='mechanic')) == (
    'You talked with Tom Birch (your mechanic, created by WoFF Mate) on 2 Sep 1916.')
# A window that only reads offers no conversation.
plain = P0Window(live=source); plain.show(); app.processEvents(); assert not any(card.buttons for card in plain.page.findChildren(WaitingCard))
''')


def test_somebody_who_waits_is_announced_outside_operations(tmp_path: Path) -> None:
    _window(tmp_path, '''
called = []; QApplication.alert = lambda *who: called.append(who)
button = w.nav_buttons['OPR-01']; assert button.text() == 'Operations'
actions.begin(career.value).result(20); refresh(); w.navigate('JRN-01'); assert not called
# The first flight of a story always brings somebody, whatever the draw.
game.log(flight(1)); refresh(); encounter, = source.story(career).encounters
waits = f'{encounter.name} wants a word'
assert w.destination == 'JRN-01' and button.text() == 'Operations (1)' and len(called) == 1
assert button.accessibleName() == f'Operations. {waits}' and button.toolTip() == waits
refresh(); w.navigate('SQD-01'); assert len(called) == 1 and button.text() == 'Operations (1)'
# The report that opens after a flight says it too, and leads to him.
w.navigate('MIS-01'); assert not cards(WaitingCard)
w._open_report(source.snapshot('MIS-01', career)[1].missions[0].mission_id)
assert [card.accessibleName() for card in cards(WaitingCard)] == [waits]
press('Hear him'); page, = w.page.findChildren(EncounterPage); page.answers[1].click()
until(lambda: button.text() == 'Operations')
assert button.accessibleName() == 'Operations' and not button.toolTip() and len(called) == 1
''')


def test_a_failed_reading_or_another_career_does_not_confuse_the_call(tmp_path: Path) -> None:
    _window(tmp_path, '''
called = []; QApplication.alert = lambda *who: called.append(who)
button = w.nav_buttons['OPR-01']; actions.begin(career.value).result(20); game.log(flight(1)); refresh()
assert len(called) == 1 and button.text() == 'Operations (1)'
# A reading that failed forgets nobody, so he is not announced twice.
true = source.story
source.story = lambda owner: CareerStory(owner, StoryState.UNREADABLE); w.navigate('DOS-01'); app.processEvents()
assert button.text() == 'Operations'
source.story = true; w.navigate('JRN-01'); app.processEvents()
assert len(called) == 1 and button.text() == 'Operations (1)'
# A flight of a career that was never on screen opens its report, and calls.
w._known_waiting.clear(); w._flights = {}; w.isActiveWindow = lambda: False
assert w._welcome_back(); app.processEvents()
assert w.destination == 'MIS-01' and cards(WaitingCard) and len(called) == 2
''')


def test_an_answer_in_progress_and_what_came_of_it_are_never_lost(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
from concurrent.futures import Future
kept = []
def keep(self, career, key, number): kept.append(Future()); return kept[-1]
Service.answer = keep
one, two = [StoryEncounter(o, k, crew[0].person, crew[0].name, 'mechanic', 4, 1) for k in 'ab']
story = replace(whole, encounters=(one, two)); source.story = lambda career: story
def page(): return w.page.findChildren(EncounterPage)[0]
failure = 'Your answer was not kept. Your records were not changed.'
w._open_encounter('a'); page().answers[0].click(); app.processEvents()
# While one answer is kept, nobody else takes one; then he does.
w._open_encounter('b'); assert not any(b.isEnabled() for b in page().answers)
w.navigate('SQD-01'); kept[0].set_result(False); until(lambda: w._talk.worked is False)
w._open_encounter('a'); assert failure in said() and page().answers[0].isEnabled()
press('Not now'); w._open_encounter('a'); assert failure not in said()
# Another window answered first: only his reply is told.
page().answers[0].click(); story = replace(whole, encounters=(replace(one, answer=2), two))
kept[1].set_result(False); until(lambda: 'Go on' in buttons()); assert failure not in said()
# Kept while the database does not answer, a page returns only where it was open.
w.navigate('SQD-01'); w._encounter = 'OPR-01', 'b'; w.navigate('MIS-01')
assert not w.page.findChildren(EncounterPage)
w.navigate('SQD-01'); assert not w.page.findChildren(EncounterPage)
# An offer that closed meanwhile leads back to the page below.
w._open_encounter('b'); page().answers[0].click(); story = replace(whole, encounters=())
kept[2].set_result(False); until(lambda: not w.page.findChildren(EncounterPage)); assert focused() == 'Squadron page heading', focused()
''')


def test_a_man_in_mourning_is_named_on_his_page_and_below_the_spirits(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
line = 'You are mourning Edward Marsh.'; his = 'He is mourning Edward Marsh.'
low = StoryBand('Low', (cause('companion killed', False, person='Edward Marsh'),))
for band in (low, StoryBand('Steady')):
    tell(0, condition=replace(whole.condition, morale=band, mourning='Edward Marsh'))
    for page in ('OPR-01', 'DOS-01'):
        w.navigate(page); text = said()
        assert text.count(line) == 1, (page, text)
        assert not band.causes or text[text.index(line) + 1].startswith('Edward Marsh had been killed by'), text
tell(0); w.navigate('OPR-01'); assert line not in said()
story = replace(whole, companions=(replace(real[0], mourning='Edward Marsh'), *real[1:])); source.story = lambda career: story
w.navigate('SQD-01'); w._open_companion(real[0].person); assert said(w.page.findChildren(CompanionPage)[0]).count(his) == 1
w.navigate('SQD-01'); w._open_companion(real[1].person); assert his not in said(w.page.findChildren(CompanionPage)[0])
''')


def test_the_squadron_card_and_what_it_weighs_on_the_pilot(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
line = 'The spirits of the squadron weigh on you.'; lift = 'The spirits of the squadron lift you.'
def spirits(word, *causes): return SquadronSpirits(o, StoryBand(word, causes))
for size in ((960, 600), (1440, 900)):
    w.resize(*size)
    tell(0, condition=replace(whole.condition, squadron='weighs'))
    for page in ('OPR-01', 'DOS-01'):
        w.navigate(page); assert said().count(line) == 1, page
    tell(0, condition=replace(whole.condition, squadron='lifts'))
    w.navigate('OPR-01'); assert said().count(lift) == 1 and line not in said()
    tell(0, squadron=spirits('Shaken', cause('companion killed', False, person='Edward Marsh'),
                             cause('companion missing', False, person='Harold Finch')))
    w.navigate('SQD-01'); [card] = cards(SquadronCard)
    assert said(card) == ['The squadron is shaken.', 'Edward Marsh had been killed by 13 Apr 1917.',
                          'Harold Finch was missing by 13 Apr 1917.', FOOTNOTE]
    assert all(b.maximum() == 0 for b in w.findChildren(QScrollBar) if b.orientation().name == 'Horizontal' and b.isVisibleTo(w))
tell(0, squadron=spirits('In high spirits', cause('formation victory')))
w.navigate('SQD-01'); assert said(cards(SquadronCard)[0])[0] == 'The squadron is in high spirits.'
tell(0, squadron=None); w.navigate('SQD-01'); assert not cards(SquadronCard)
# A change since the last flight.
source.story = lambda career: replace(whole, changes=(StoryChange(
    o, StorySubject.SQUADRON, 'Steady', 'In high spirits', cause('claim confirmed')),))
w.navigate('OPR-01'); text = said(cards(SinceCard)[0])
assert text[text.index('The squadron is in high spirits') + 1] == (
    'Your victory had been confirmed by 13 Apr 1917. Before, it was steady.')
''')


def test_the_goal_from_the_list_to_the_end(tmp_path: Path) -> None:
    _window(tmp_path, '''
actions.begin(career.value).result(20); game.log(flight(1)); refresh()
w.navigate('OPR-01'); assert not cards(GoalCard); w.navigate('DOS-01')
def button(caption): return next(b for b in w.page.findChildren(QPushButton) if b.text() == caption)
[card] = cards(GoalCard); assert said(card)[0] == 'What do you want to do?' and said(card).count(FOOTNOTE) == 1
assert not button('Set this goal').isEnabled()
card.choices['three victories'].click(); assert button('Set this goal').isEnabled()
assert card.choices['three victories'].accessibleName() == 'Three confirmed victories. Last day: 1 Nov 1916'
# An import draws the page again, and the mark stays.
card.choices['three victories'].setFocus(); game.log(flight(1), flight(2)); refresh(); [card] = cards(GoalCard)
assert card.choices['three victories'].isChecked() and w.focusWidget() is card.choices['three victories']
# A failure keeps the card and the mark.
whole = RpgImport.set_goal
def fails(self, *_): time.sleep(.3); raise sqlite3.OperationalError('injected')
RpgImport.set_goal = fails; press('Set this goal'); assert not button('Setting it\\u2026').isEnabled()
assert not any(one.isEnabled() for one in cards(GoalCard)[0].choices.values())
failure = 'Your goal was not set. Your records were not changed.'
until(lambda: failure in said()); assert focused() == failure and cards(GoalCard)[0].choices['three victories'].isChecked()
# What came of it on another page is told on the next visit, once.
press('Set this goal'); w.navigate('SQD-01'); until(lambda: not any(d.working for d in w._desks.values()))
w.navigate('DOS-01'); assert failure in said(); w.navigate('SQD-01'); w.navigate('DOS-01'); assert failure not in said()
RpgImport.set_goal = whole; cards(GoalCard)[0].choices['three victories'].click(); press('Set this goal')
until(lambda: 'What you have set yourself' in said()); assert focused() == 'What you have set yourself'
text = said(cards(GoalCard)[0]); assert text[1:] == ['Three confirmed victories', 'Last day: 2 Nov 1916', 'None so far.', FOOTNOTE]
# A window that only reads tells the goal, without a button.
plain = P0Window(live=source); plain.show(); plain.navigate('DOS-01'); app.processEvents()
[told] = plain.page.findChildren(GoalCard); assert not told.findChildren(QPushButton); plain.close()
# It ended elsewhere while the player gave it up: the card, now with the list, still says what failed.
real = RpgImport.give_up_goal
def late(self, pilot, key): real(self, pilot, key); raise ValueError
RpgImport.give_up_goal = late; press('Give it up'); press('Give it up'); line = 'Your goal was not given up. Your records were not changed.'
until(lambda: line in said()); assert focused() == line and not any('was not set' in t for t in said()); RpgImport.give_up_goal = real
cards(GoalCard)[0].choices['three victories'].click(); press('Set this goal'); until(lambda: 'What you have set yourself' in said())
# Giving up asks first.
press('Give it up'); assert 'You have only just chosen it. You may choose again.' in said()
press('Keep it'); assert 'Keep it' not in buttons()
game.log(flight(1), flight(2), flight(3)); refresh(); press('Give it up')
assert 'This will weigh on you as if you had missed it.' in said(); press('Give it up')
until(lambda: 'What do you want to do?' in said()); assert focused() == 'What do you want to do?'
assert 'three victories' not in cards(GoalCard)[0].choices  # Not again so soon.
with sqlite3.connect(path) as db: assert db.execute("SELECT COUNT(*) FROM rpg_changes WHERE rule LIKE 'goal given up%'").fetchone() == (1,)
''')


def test_every_goal_fits_and_its_end_is_told(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
from woff.rpg_goals import GOALS
men = ('Alexander Fotheringham-Able', 'Blair Baker', 'Casey Cole')
every = tuple(StoryGoal(name, when, men if 'companion' in name else ()) for name in GOALS)
for size in ((1440, 900), (680, 520)):
    w.resize(*size)
    for goals in (PilotGoals(o, None, every, 'a medal'), PilotGoals(o, closed='a medal'),
                  *(PilotGoals(o, OpenGoal(one, 'k', GOALS[one.name].kind, 1, 2, True)) for one in every)):
        tell(0, goals=goals); w.navigate('OPR-01'); w.navigate('DOS-01'); [card] = cards(GoalCard)
        if goals.possible:
            card.choices['no companion lost, 15 days'].click()
            assert 'These men count: Alexander Fotheringham-Able, Blair Baker and Casey Cole.' in said(card)
            card.choices['a medal'].click(); assert not any('men count' in t for t in said(card))
        assert w.scroll_area.horizontalScrollBar().maximum() == 0, (size, goals)
        assert ('This goal was closed. It does not count against you.' in said(card)) == bool(goals.closed)
        for label in card.findChildren(RuledText):
            if label.isVisibleTo(w): top = label.mapTo(card, label.rect().topLeft()).y(); assert (top - 24) % 28 == 0, (size, label.text(), top)
tell(0, goals=PilotGoals(o)); w.navigate('OPR-01'); w.navigate('DOS-01'); assert not cards(GoalCard)
for end, line in (('met', 'You did what you set out to do.'), ('missed', 'You did not do what you set out to do.')):
    source.story = lambda career, end=end: replace(whole, changes=(StoryChange(o, StorySubject.GOAL, 'a medal', end),))
    w.navigate('DOS-01'); w.navigate('OPR-01'); text = said(cards(SinceCard)[0]); assert text[text.index(line) + 1] == 'A medal.'
''')


def test_every_encounter_fits_and_a_closed_answer_says_why(tmp_path: Path) -> None:
    _window(tmp_path, RICH + '''
from woff.p0_desktop.encounter_lines import CLOSED, LINES
def waits(number, opening, role, **more):
    return StoryEncounter(o, f'{number}{opening}{role}', real[0].person, 'Alexander Fotheringham-Able', role, number, opening, 'Edward Marsh', **more)
every = [waits(n, opening, role, closed=('E', '', ''), answer=answer) for n in LINES
         for opening, role, answer in ((1, 'adjutant', 0), (2, '', 2))]
story = replace(whole, encounters=tuple(every)); source.story = lambda career: story
for size in ((1440, 900), (680, 520)):
    w.resize(*size)
    for one in every:
        w._open_encounter(one.key); app.processEvents(); page, = w.page.findChildren(EncounterPage)
        assert w.scroll_area.horizontalScrollBar().maximum() == 0, (size, one.key)
        text = said(page); assert not any('{' in t for t in text)
        assert (CLOSED['E'] in text and len(page.answers) == 2) if not one.answer else (not page.answers and 'Go on' in buttons())
        for label in page.findChildren(RuledText):
            top = label.mapTo(page, label.rect().topLeft()).y(); assert (top - 24) % 28 == 0 and label.height() % 28 == 0, (one.key, label.text())
        for b in page.answers: assert b.height() >= b.sizeHint().height() - 28 and b.width() <= page.width()
    story = replace(whole, encounters=tuple(every[0:6:2])); w.navigate('OPR-01'); assert len(cards(WaitingCard)[0].buttons) == 3
    assert w.scroll_area.horizontalScrollBar().maximum() == 0
    story = replace(whole, encounters=tuple(every))
# The men of the flights have their own card and page.
men = [replace(real[0], person=f'airman:{n}', name=n, from_flights=True, absent=n == 'Dan Dell') for n in ('Cy Cole', 'Dan Dell')]
story = replace(whole, companions=(*whole.companions, *men)); w.navigate('SQD-01')
[card] = cards(FlightCard); text = said(card)
assert text[:2] == ['Men who fly with you', 'Known to WoFF Mate by name, from your flights'] and text.count(FOOTNOTE) == 1
assert text.count('You have not flown together lately.') == 1
press('Dan Dell'); page, = w.page.findChildren(CompanionPage)
assert 'Known to WoFF Mate by name, from your flights' in said(page) and 'Rank' not in said(page)
press('Back to the squadron'); assert focused().startswith('Page of Dan Dell')
''')


def test_text_on_ruled_paper_has_enough_contrast() -> None:
    from woff.ui_theme import COLORS

    def light(color: str) -> float:
        parts = [int(COLORS[color][start:start + 2], 16) / 255 for start in (1, 3, 5)]
        linear = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in parts]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    for ink in ("color.text.ink", "color.text.muted-ink"):
        for paper in ("color.surface.paper-raised", "color.decor.rule"):
            assert (light(paper) + 0.05) / (light(ink) + 0.05) >= 4.5, (ink, paper)
