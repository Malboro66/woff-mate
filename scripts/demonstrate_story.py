"""Demonstrate on a copy of this computer's database that the squadron story is repeatable and safe.

    python scripts/demonstrate_story.py --config config.json

Product Gate C asks for this record. The database is only copied, the game's files are only
read, and everything happens in a temporary folder that is deleted at the end. The report has
counts and no name, path or text of the campaign, so it can be shared. Close the game and
WoFF Mate first: a file that changes meanwhile makes a check fail.
"""
from __future__ import annotations

import argparse
import json
import logging
import random
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from demonstrate_recovery import (  # noqa: E402
    contents,
    copy_database,
    fingerprint,
    healthy,
    rows,
    run_import,
)

from woff.config import WatchdogConfig, load_config  # noqa: E402
from woff.database import DatabaseManager  # noqa: E402
from woff.repositories.rpg_tables import PROJECTIONS, RPG_TABLES  # noqa: E402
from woff.repositories.rpg_world import StoredWorld  # noqa: E402
from woff.rpg_companions import companions  # noqa: E402
from woff.rpg_condition import RESTING_MORALE, project_condition  # noqa: E402
from woff.rpg_encounters import OPEN, closed_by, offers  # noqa: E402
from woff.rpg_events import (  # noqa: E402
    EVIDENCE_EVENTS,
    IN_SERVICE,
    RULESET_VERSION,
    Event,
    Evidence,
    career_events,
    current_events,
    derive,
    event_id,
    event_key,
)
from woff.rpg_formation import formation_drafts  # noqa: E402
from woff.rpg_goals import chosen  # noqa: E402
from woff.rpg_grief import Losses, losses  # noqa: E402
from woff.rpg_import import RpgImport  # noqa: E402
from woff.rpg_outcomes import died  # noqa: E402
from woff.rpg_squadron import HIGH, RESTING, project_squadron, word  # noqa: E402
from woff.rpg_story import Standing, standings  # noqa: E402
from woff.version import SCHEMA_VERSION  # noqa: E402

_STORY = tuple(RPG_TABLES)
_ORDERS = 5


def stories(db: DatabaseManager) -> list[StoredWorld]:
    found = [db.rpg_worlds.find(pilot) for [pilot] in rows(Path(db.db_path), "SELECT pilotId FROM rpg_worlds")]
    return [stored for stored in found if stored is not None]


def table(database: Path, name: str, world: str = "") -> list[tuple[Any, ...]]:
    column = "id" if name == "rpg_worlds" else "worldId"
    chosen = f" WHERE {column} = '{world}'" if world else ""
    return sorted(rows(database, f"SELECT * FROM {name}{chosen}"), key=repr)


def story_of(database: Path, world: str) -> dict[str, list[tuple[Any, ...]]]:
    return {name: table(database, name, world) for name in _STORY}


def forget_last_dossiers(database: Path, active: list[StoredWorld]) -> None:
    with closing(sqlite3.connect(database)) as connection, connection:
        for stored in active:
            for [record] in connection.execute(
                    "SELECT id FROM dossier_records WHERE pilotId = ? ORDER BY campaign_date DESC, rowid DESC LIMIT 1",
                    (stored.world.career_id,)).fetchall():
                connection.execute("DELETE FROM dossier_record_members WHERE recordId = ?", (record,))
                connection.execute("DELETE FROM dossier_records WHERE id = ?", (record,))


def shuffled(evidence: Evidence, seed: int) -> Evidence:
    """The same evidence, as if the files had been read in another order."""
    chance = random.Random(seed)

    def mixed(values: dict[Any, Any]) -> dict[Any, Any]:
        items = list(values.items())
        chance.shuffle(items)
        return dict(items)

    return replace(
        evidence, missions=mixed(evidence.missions), claims=mixed(evidence.claims),
        confirmations=mixed(evidence.confirmations), flights=mixed(evidence.flights),
        dossiers=chance.sample(evidence.dossiers, len(evidence.dossiers)))


def agrees(stored: StoredWorld, evidence: Evidence, ledger: list[Event]) -> bool:
    """Whether the evidence alone gives the events that the story has, apart from what was drawn."""
    drafts = derive(stored.world, evidence, ledger) + formation_drafts(stored.world, evidence, ledger)
    given = {event_key(stored.world.world_id, draft.event_type, draft.parts): (draft.date, draft.payload)
             for draft in drafts}
    kept = {event.event_key: (event.effective_at, event.facts)
            for event in current_events(ledger) if event.event_type in EVIDENCE_EVENTS}
    return given.keys() == kept.keys() and all(
        day == kept[key][0] and all(kept[key][1].get(name) == value for name, value in payload.items()
                                    if name != "title")
        for key, (day, payload) in given.items())


def ending(events: list[Event], pilot: str) -> str:
    return min((event.effective_at for event in events
                if event.event_type == "mission_flown" and died(event)
                or event.event_type == "status_changed" and event.aggregate_id == pilot
                and event.facts["after"] == "killed"), default="")


def lowered(ledger: list[Event], first: Callable[[int], str]) -> bool:
    """Whether the invented loss took 15 from the squadron on the first day, and nothing is left of it on the last."""
    told = project_squadron(ledger)
    without = project_squadron([event for event in ledger if event.effective_at < first(1)])
    was, now = without.value(first(1)), told.value(first(1))
    return (was is not None and now == max(0, was - 15) and told.value(first(41)) == RESTING
            and (word(was) == HIGH or told.weight(first(1)) > 0))


def open_goal(ledger: list[Event]) -> str:
    return next((one.key for one in chosen(career_events(ledger)[1]) if not one.end), "")


def aim(db: DatabaseManager, stored: StoredWorld) -> bool | None:
    """Whether a goal is set once, and given up on the same date without a trace, or nothing if none is possible."""
    world, pilot, rpg = stored.world.world_id, stored.world.career_id, RpgImport(db)
    path = Path(db.db_path)
    if left := open_goal(db.rpg_worlds.ledger(world)):
        rpg.give_up_goal(pilot, left)
    possible = db.rpg_worlds.possible_goals(pilot)
    if not possible:
        return None
    states = table(path, "rpg_states", world)
    rpg.set_goal(pilot, possible[0].name)
    kept = story_of(path, world)
    try:
        rpg.set_goal(pilot, possible[0].name)
        return False
    except ValueError:
        refused = story_of(path, world) == kept
    rpg.give_up_goal(pilot, open_goal(db.rpg_worlds.ledger(world)))
    return refused and table(path, "rpg_states", world) == states and not open_goal(db.rpg_worlds.ledger(world))


def lose_a_friend(db: DatabaseManager, stored: StoredWorld) -> tuple[bool, bool] | None:
    """Whether an invented loss gives the grief of a friend and lowers the squadron, or nothing if none can be invented."""
    pilot, world = stored.world.career_id, stored.world.world_id
    if left := open_goal(db.rpg_worlds.ledger(world)):
        RpgImport(db).give_up_goal(pilot, left)  # Its end would move his morale in the days that are compared.
    ledger, today = db.rpg_worlds.ledger(world), stored.projected_at or stored.world.activation
    found = standings(pilot, career_events(ledger, today)[1])
    last = rows(Path(db.db_path), f"SELECT id FROM dossier_records WHERE pilotId = '{pilot}' "
                                  "ORDER BY campaign_date DESC, rowid DESC LIMIT 1")
    stated = {person for [person] in rows(Path(db.db_path), "SELECT wingmanId FROM dossier_record_members "
                                          f"WHERE recordId = '{last[0][0]}'")} if last else set()
    recorded = db.rpg_worlds.last_recorded(pilot)
    friend = next((person for person in sorted(stated) if person in companions(ledger, today)
                   and found.get(person, Standing()).status == IN_SERVICE), "")
    if not friend or found.get(pilot, Standing()).status != IN_SERVICE:
        return None

    def later(days: int) -> str:
        return (date.fromisoformat(today) + timedelta(days=days)).isoformat()

    def dossier(day: str) -> None:
        name = f"demonstration-{world}-{day}"
        with db.transaction(immediate=True) as connection:
            connection.execute(
                "INSERT INTO dossier_records (id, pilotId, campaign_date, content_digest, missions, status, rank) "
                "SELECT ?, pilotId, ?, ?, missions, 'In Service', rank FROM dossier_records WHERE id = ?",
                (name, day, name, last[0][0]))
            connection.execute(
                "INSERT INTO dossier_record_members (recordId, wingmanId, rank, status, missions) "
                "SELECT ?, wingmanId, rank, CASE wingmanId WHEN ? THEN 'Killed' ELSE status END, missions "
                "FROM dossier_record_members WHERE recordId = ?", (name, friend, last[0][0]))
            RpgImport(db).dossier_added(pilot)

    def talk(index: int) -> Event:
        parts = ("demonstration", index)
        key = event_key(world, "encounter_resolved", parts)
        return Event(
            event_id(key, 1), key, 1, False, world, "relationship", "|".join(sorted((friend, pilot))),
            "encounter_resolved", json.dumps({
                "effects": [{"owner": friend, "person": pilot, "regard": 8}], "familiarity": 10}),
            today, "", recorded, "Rule", (), (), parts)

    with db.transaction(immediate=True):
        db.rpg_worlds._add_events([talk(index) for index in range(10)])  # only in this copy
    dossier(later(1))
    grief = [one for one in losses(db.rpg_worlds.ledger(world)).griefs
             if (one.mourner, one.person) == (pilot, friend)]
    if [one.size for one in grief] != [20] or grief[0].remaining(later(1)) != 20 or grief[0].remaining(later(21)):
        return False, False
    dossier(later(41))
    ledger = db.rpg_worlds.ledger(world)
    without = project_condition(ledger, later(6), lost=Losses()).condition.morale
    mourned = (project_condition(ledger, later(6)).condition.morale < without
               and project_condition(ledger, later(41)).condition.morale == RESTING_MORALE)
    return mourned, lowered(ledger, later)


def demonstrate(config: WatchdogConfig) -> bool:
    results: list[bool] = []

    def check(passed: bool, text: str) -> None:
        results.append(passed)
        print(f"[{'PASS' if passed else 'FAIL'}] {text}")

    before = fingerprint(config.watch_paths)
    print(f"Schema {SCHEMA_VERSION}, rules {RULESET_VERSION}, Python {sys.version.split()[0]}, {sys.platform}; "
          f"{len(before)} campaign files")
    with tempfile.TemporaryDirectory(prefix="woff-mate-story-", ignore_cleanup_errors=True) as folder:
        home = Path(folder)

        def on(name: str, source: Path) -> tuple[Path, WatchdogConfig]:
            path = home / name / "campaign.sqlite"
            path.parent.mkdir()
            copy_database(source, path)
            return path, replace(config, export_path=str(path), backup_export=False,
                                 discovery_log_path=str(path.parent / "discovery.log"))

        def opened(path: Path, work: Callable[[DatabaseManager], Any]) -> Any:
            with closing(DatabaseManager(str(path))) as db:
                return work(db)

        mine, mine_config = on("mine", Path(config.export_path))
        had = table(mine, "rpg_events")
        done = run_import(mine_config)
        every = opened(mine, stories)
        older = [stored for stored in every if stored.ruleset_version < RULESET_VERSION]
        now = table(mine, "rpg_events")
        check(done and healthy(mine) and bool(every) and set(had) <= set(now),
              f"{len(every)} stories; none of their {len(had)} events was changed, and {len(now) - len(had)} were added")

        states = {stored.world.world_id: table(mine, "rpg_states", stored.world.world_id) for stored in older}

        def move(db: DatabaseManager) -> None:
            for stored in older:
                RpgImport(db).adopt_ruleset(stored.world.career_id)

        unmoved, _ = on("unmoved", mine)
        opened(mine, move)
        active = [stored for stored in opened(mine, stories) if stored.ruleset_version == RULESET_VERSION]
        moved = table(mine, "rpg_events")
        # A story that waited for the new rules also receives what the files stated meanwhile, which moves its states.
        before_move, after_move = (
            {world: len(rows(path, f"SELECT 1 FROM rpg_events WHERE worldId = '{world}' "
                                   "AND eventType NOT IN ('rules_changed', 'encounter_considered')")) for world in states}
            for path in (unmoved, mine))
        dates = {stored.world.world_id: stored.projected_at for stored in active}
        still = [stored.world.world_id for stored in older
                 if before_move[stored.world.world_id] == after_move[stored.world.world_id]
                 and dates.get(stored.world.world_id) == stored.projected_at]
        check(len(active) == len(every) and set(now) <= set(moved)
              and all(table(mine, "rpg_states", world) == states[world] for world in still),
              f"{len(older)} older stories moved to these rules in the copy: no past event changed, {len(moved) - len(now)} "
              f"were added, and the present states of the {len(still)} without waiting evidence are the same")
        if not active:
            print("RESULT: FAIL")
            return False
        whole = contents(mine)
        story = {name: table(mine, name) for name in _STORY}
        check(run_import(mine_config) and contents(mine) == whole
              and {name: table(mine, name) for name in _STORY} == story, "importing again changes nothing of any story")

        rebuilt, _ = on("rebuilt", mine)

        def rebuild(db: DatabaseManager) -> None:
            for stored in active:
                db.rpg_worlds.rebuild(stored.world.career_id)

        opened(rebuilt, rebuild)
        check(all(table(rebuilt, name) == story[name] for name in _STORY),
              f"the {sum(len(story[name]) for name in PROJECTIONS)} calculated states, memories and causes, deleted and "
              "calculated again from the events, are the same")

        def orders(db: DatabaseManager) -> int:
            equal = 0
            for stored in active:
                evidence, ledger = db.rpg_worlds.evidence(stored.world), db.rpg_worlds.ledger(stored.world.world_id)
                equal += sum(agrees(stored, shuffled(evidence, seed), ledger) for seed in range(_ORDERS))
            return equal

        equal = opened(mine, orders)
        check(equal == _ORDERS * len(active),
              f"{equal} of {_ORDERS * len(active)} other orders of what the files stated give the same events")

        # Both copies lose the last Dossier of each story, which the import has to bring back.
        sound, sound_config = on("sound", mine)
        failing, failing_config = on("failing", mine)
        for copy in (sound, failing):
            forget_last_dossiers(copy, active)
        left = len(table(sound, "dossier_records"))
        restored = run_import(sound_config) and len(table(sound, "dossier_records")) - left
        expected = contents(sound)

        def broken(*_arguments: Any) -> Any:
            raise ValueError

        with patch("woff.repositories.rpg_world.derive", broken):
            kept = run_import(failing_config)
        kept = kept and {name: found for name, found in contents(failing).items() if name not in _STORY} == {
            name: found for name, found in expected.items() if name not in _STORY}
        waited = len(rows(failing, "SELECT 1 FROM rpg_worlds WHERE projectedAt IS NULL"))
        repaired = run_import(failing_config) and all(table(failing, name) == story[name] for name in _STORY)
        check(kept and 0 < restored == waited and repaired,
              f"with the rules made to fail in {waited} stories, {restored} missing Dossiers were still imported, no "
              "record of the game was lost, and the next import repaired the stories")

        answering, _ = on("answering", mine)
        answered = alone = refused = 0

        def answer(db: DatabaseManager) -> None:
            nonlocal answered, alone, refused
            rpg = RpgImport(db)
            for stored in active:
                world, pilot = stored.world.world_id, stored.world.career_id
                ledger = db.rpg_worlds.ledger(world)
                today = stored.projected_at or stored.world.activation
                waiting = [offer for offer, state in offers(ledger, today) if state == OPEN]
                if not waiting:
                    continue
                condition = project_condition(ledger, today).condition
                number = next(number for number in (1, 2, 3)
                              if not closed_by(waiting[0].encounter, number, condition))
                others = [other.world.world_id for other in every if other.world.world_id != world]
                untouched = [story_of(answering, other) for other in others]
                rpg.answer(pilot, waiting[0].key, number)
                answered += 1
                alone += untouched == [story_of(answering, other) for other in others]
                kept = story_of(answering, world)
                try:
                    rpg.answer(pilot, waiting[0].key, number)
                except ValueError:
                    refused += story_of(answering, world) == kept

        opened(answering, answer)
        if answered:
            check(answered == alone == refused and healthy(answering),
                  f"{answered} waiting conversations answered in a copy: no other story changed, and a second answer "
                  "was refused")
        else:
            print("[----] no conversation is waiting, so none was answered")

        aiming, _ = on("aiming", mine)
        aimed = []
        for stored in active:
            others = [other.world.world_id for other in every if other.world.world_id != stored.world.world_id]
            untouched = [story_of(aiming, other) for other in others]
            done_well = opened(aiming, lambda db, stored=stored: aim(db, stored))
            if done_well is not None:
                aimed.append(done_well and untouched == [story_of(aiming, other) for other in others])
        if aimed:
            check(all(aimed) and healthy(aiming),
                  f"in {len(aimed)} stories a goal was set in a copy: a second one was refused, giving it up on the same "
                  "date left every state as it was, and no other story changed")
        else:
            print("[----] no story can set a goal now, so none was set")

        mourning, _ = on("mourning", mine)
        mourned, subdued = [], []
        for stored in active:
            others = [other.world.world_id for other in active if other is not stored]
            untouched = [story_of(mourning, other) for other in others]
            lost = opened(mourning, lambda db, stored=stored: lose_a_friend(db, stored))
            if lost is not None:
                mourned.append(lost[0] and untouched == [story_of(mourning, other) for other in others])
                subdued.append(lost[1])
        if mourned:
            check(all(mourned) and healthy(mourning),
                  f"in {len(mourned)} stories a friend was killed in an invented Dossier: 20 days of grief, a lower "
                  "morale that came back after them, and no other story changed")
            check(all(subdued),
                  f"in {len(subdued)} stories the same loss lowered the spirits of the squadron, which came back")
        else:
            print("[----] no story has a man in service, so no loss was invented")

        late = ended = 0
        for stored in active:
            pilot, events = career_events(opened(mine, lambda db, world=stored.world: db.rpg_worlds.ledger(world.world_id)))
            if end := ending(events, pilot):
                ended += 1
                late += sum(event.event_type.startswith("encounter") and event.effective_at > end for event in events)
        check(late == 0, f"{ended} stories ended with the death of the pilot, and {late} conversations came after it")
    check(fingerprint(config.watch_paths) == before, "the game's files are the same as before")
    print("RESULT:", "PASS" if all(results) else "FAIL")
    return all(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", type=Path, required=True)
    options = parser.parse_args()
    if not options.config.is_file():
        parser.error("the configuration file does not exist")
    logging.disable(logging.CRITICAL)
    try:
        config = load_config(str(options.config))
    except Exception as error:  # noqa: BLE001 - its text may have a path
        parser.error(f"the configuration file cannot be read ({type(error).__name__})")
    if not Path(config.export_path).is_file():
        parser.error("there is no database at the configured place")
    try:
        return 0 if demonstrate(config) else 1
    except Exception as error:  # noqa: BLE001 - its text may have a path
        print("RESULT: FAIL,", type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
