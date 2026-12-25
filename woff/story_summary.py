"""The social RPG of a stored career as short lines of words, for the terminal. It only reads."""
from __future__ import annotations

import sqlite3

from .repositories.career_reader import CareerReader
from .rpg_companions import companions
from .rpg_condition import CAREER_ENDED, band
from .rpg_events import career_events
from .rpg_social import regard_band
from .rpg_story import Standing, standings
from .rpg_traits import held_traits

_STATES = (("Body", "fatigue"), ("Spirits", "morale"), ("Nerves", "stress"))
_ORIGIN = " (created by WoFF Mate)"


def story_lines(connection: sqlite3.Connection, pilot_id: str) -> list[tuple[str, str]] | None:
    """Captions and words, or None for a career without the social RPG."""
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
        if standing.get(person, Standing()).status == "killed":
            continue
        name = f"{companion.name}{_ORIGIN}" if companion.fictional else names.get(person, "")
        if name:
            lines.append((name, f"{regard_band(values[person, pilot, 'regard']).lower()} toward the pilot"))
    return lines
