"""The social RPG of a stored career as short lines of words, for the terminal. It only reads."""
from __future__ import annotations

import logging
import sqlite3

from .repositories.career_reader import CareerReader
from .rpg_companions import companions
from .rpg_condition import band
from .rpg_events import career_events
from .rpg_outcomes import CAREER_ENDED
from .rpg_social import regard_band
from .rpg_story import Standing, standings
from .rpg_traits import held_traits

log = logging.getLogger("WoFFWatch")
_UNREADABLE = [("Story", "could not be read. Your records were not changed.")]
_STATES = (("Body", "fatigue"), ("Spirits", "morale"), ("Nerves", "stress"))
_ORIGIN = " (created by WoFF Mate)"


def story_lines(connection: sqlite3.Connection, pilot_id: str) -> list[tuple[str, str]] | None:
    """Captions and words, or None for a career without the social RPG.

    Everything is read in one transaction, so an import in progress is never half shown.
    """
    own_transaction = not connection.in_transaction
    try:
        if own_transaction:
            connection.execute("BEGIN")
        return _told(connection, pilot_id)
    except (sqlite3.Error, LookupError, RecursionError, StopIteration, TypeError, ValueError) as error:
        # The values could hold a simulated number, so only the kind of error is written.
        log.warning("the squadron story could not be read: %s", type(error).__name__)
        return _UNREADABLE
    finally:
        if own_transaction and connection.in_transaction:
            connection.rollback()


def _told(connection: sqlite3.Connection, pilot_id: str) -> list[tuple[str, str]] | None:
    reader = CareerReader(connection)
    world = reader.story_world(pilot_id) if reader.has_stories() else None
    if world is None:
        return None
    identity, today = str(world["id"]), str(world["projectedAt"] or world["activation"])
    ledger = reader.story_events(identity)
    pilot, events = career_events(ledger, today)
    values = {(owner, person, state): value for _, owner, person, state, value
              in reader.story_rows("rpg_states", identity, "owner")}
    standing = standings(pilot, events)
    ended = standing.get(pilot, Standing()).status in CAREER_ENDED
    lines = [("Story began after", str(world["activation"]))]
    if ended:
        lines.append(("Career", "ended"))
    else:
        lines += [(caption, band(state, values[pilot, "", state])) for caption, state in _STATES]
    lines.append(("Known for", ", ".join(sorted(held_traits(ledger, today))) or "nothing yet"))
    names = {str(row["id"]): " ".join(f"{row['fName'] or ''} {row['sName'] or ''}".split())
             for row in reader.names(pilot_id)}
    for person, companion in sorted(companions(ledger, today).items()):
        if standing.get(person, Standing()).status == "killed" or companion.until and today >= companion.until:
            continue
        name = f"{companion.name}{_ORIGIN}" if companion.fictional else names.get(person, companion.name)
        if name:
            lines.append((name, f"{regard_band(values[person, pilot, 'regard']).lower()} toward the pilot"))
    return lines
