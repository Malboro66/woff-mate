"""Demonstrate on a copy of this computer's database that the squadron story is repeatable and safe.

    python scripts/demonstrate_story.py --config config.json

Product Gate C asks for this record. The database is only copied, the game's files are only
read, and everything happens in a temporary folder that is deleted at the end. The report has
counts and no name, path or text of the campaign, so it can be shared. Close the game and
WoFF Mate first: a file that changes meanwhile makes a check fail.
"""
from __future__ import annotations

import argparse
import logging
import random
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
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
from woff.rpg_condition import project_condition  # noqa: E402
from woff.rpg_encounters import OPEN, closed_by, offers  # noqa: E402
from woff.rpg_events import (  # noqa: E402
    EVIDENCE_EVENTS,
    RULESET_VERSION,
    Event,
    Evidence,
    career_events,
    current_events,
    derive,
    event_key,
)
from woff.rpg_formation import formation_drafts  # noqa: E402
from woff.rpg_import import RpgImport  # noqa: E402
from woff.rpg_outcomes import died  # noqa: E402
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
        active = [stored for stored in every if stored.ruleset_version == RULESET_VERSION]
        now = table(mine, "rpg_events")
        check(done and healthy(mine) and bool(active) and set(had) <= set(now),
              f"{len(active)} of {len(every)} stories use these rules; none of their {len(had)} events was changed, "
              f"and {len(now) - len(had)} were added")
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
