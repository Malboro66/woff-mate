"""The tables of the social RPG, described once for their creation and certification."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Table:
    columns: dict[str, str]
    """Type of each column, with ``NOT NULL`` when the value is always known."""
    key: tuple[str, ...]
    unique: tuple[str, ...] = ()
    references: tuple[tuple[str, str], ...] = (("worldId", "rpg_worlds"),)
    """Columns that hold the ``id`` of another table."""

    def types(self) -> dict[str, str]:
        return {name: kind.split()[0] for name, kind in self.columns.items()}

    def not_null(self) -> tuple[str, ...]:
        return tuple(name for name, kind in self.columns.items() if "NOT NULL" in kind)

    def nullable(self) -> tuple[str, ...]:
        return tuple(name for name in self.columns if name not in self.not_null())

    def foreign_keys(self) -> set[tuple[str, str, str]]:
        return {(column, table, "id") for column, table in self.references}

    def create_sql(self, name: str) -> str:
        parts = [f"{column} {kind}" for column, kind in self.columns.items()]
        parts.append(f"PRIMARY KEY({', '.join(self.key)})")
        if self.unique:
            parts.append(f"UNIQUE({', '.join(self.unique)})")
        parts += [
            f"FOREIGN KEY({column}) REFERENCES {table}(id)" for column, table in self.references
        ]
        return f"CREATE TABLE IF NOT EXISTS {name} (\n    " + ",\n    ".join(parts) + "\n)"


_WORLD = {"worldId": "TEXT NOT NULL"}
# ``recordKey`` is the normalized identity of the record, and ``number`` separates the
# records that share it.
_RECORD = {**_WORLD, "recordKey": "TEXT NOT NULL", "number": "INTEGER NOT NULL"}
_RECORD_KEY = ("worldId", "recordKey", "number")

RPG_TABLES: dict[str, Table] = {
    "rpg_worlds": Table(
        {
            "id": "TEXT NOT NULL",
            "pilotId": "TEXT NOT NULL",
            "activation": "TEXT NOT NULL",
            "nation": "TEXT NOT NULL",
            "rulesetVersion": "INTEGER NOT NULL",
            "projectedAt": "TEXT",
            "recordedAt": "TEXT NOT NULL",
        },
        key=("id",), unique=("pilotId",), references=(("pilotId", "pilots"),),
    ),
    # Evidence: what the files of the career stated. The Dossiers are in dossier_records.
    "rpg_mission_records": Table(
        {
            **_RECORD,
            "date": "TEXT NOT NULL",
            "time": "TEXT NOT NULL",
            "aircraft": "TEXT NOT NULL",
            "rawType": "TEXT NOT NULL",
            "result": "TEXT NOT NULL",
            "damaged": "INTEGER",
            "landedHome": "INTEGER",
            "tookOff": "INTEGER",
            "landed": "INTEGER",
            "shotDownEnemy": "INTEGER",
        },
        key=_RECORD_KEY,
    ),
    "rpg_claim_records": Table(
        {
            **_RECORD,
            "date": "TEXT NOT NULL",
            "time": "TEXT NOT NULL",
            "aircraft": "TEXT NOT NULL",
            "enemy": "TEXT NOT NULL",
            "confirmed": "INTEGER",
            "confirmationSeen": "TEXT",
            "rejectionSeen": "TEXT",
        },
        key=_RECORD_KEY,
    ),
    "rpg_confirmation_records": Table(
        {
            **_RECORD,
            "missionDate": "TEXT NOT NULL",
            "missionTime": "TEXT NOT NULL",
            "aircraft": "TEXT NOT NULL",
            "enemy": "TEXT NOT NULL",
            "date": "TEXT NOT NULL",
            "time": "TEXT NOT NULL",
        },
        key=_RECORD_KEY,
    ),
    # The formation of each mission. ``historical`` is a name in the game's files of real pilots.
    "rpg_flight_records": Table(
        {
            **_RECORD,
            "squadron": "TEXT NOT NULL",
            "name": "TEXT NOT NULL",
            "historical": "INTEGER NOT NULL",
        },
        key=_RECORD_KEY,
    ),
    # The ledger. Rows are only added.
    "rpg_events": Table(
        {
            "id": "TEXT NOT NULL",
            **_WORLD,
            "eventKey": "TEXT NOT NULL",
            "revision": "INTEGER NOT NULL",
            "withdrawn": "INTEGER NOT NULL",
            "aggregateType": "TEXT NOT NULL",
            "aggregateId": "TEXT NOT NULL",
            "eventType": "TEXT NOT NULL",
            "payload": "TEXT NOT NULL",
            "effectiveAt": "TEXT NOT NULL",
            "effectiveTime": "TEXT NOT NULL",
            "recordedAt": "TEXT NOT NULL",
            "eventOrigin": "TEXT NOT NULL",
            "sourceEvidence": "TEXT NOT NULL",
            "causalParentIds": "TEXT NOT NULL",
            "keyParts": "TEXT NOT NULL",
            "eventSchemaVersion": "INTEGER NOT NULL",
            "rulesetVersion": "INTEGER NOT NULL",
        },
        key=("id",), unique=("worldId", "eventKey", "revision"),
    ),
    # Projections: calculated from the ledger, and rebuilt from it at any time.
    "rpg_states": Table(
        {
            **_WORLD,
            "owner": "TEXT NOT NULL",
            "person": "TEXT NOT NULL",
            "state": "TEXT NOT NULL",
            "value": "INTEGER NOT NULL",
        },
        key=("worldId", "owner", "person", "state"),
    ),
    "rpg_memories": Table(
        {
            **_WORLD,
            "owner": "TEXT NOT NULL",
            "eventKey": "TEXT NOT NULL",
            "person": "TEXT NOT NULL",
            "kind": "TEXT NOT NULL",
            "date": "TEXT NOT NULL",
            "initial": "INTEGER NOT NULL",
        },
        key=("worldId", "owner", "eventKey", "person"),
    ),
    "rpg_changes": Table(
        {
            **_WORLD,
            "number": "INTEGER NOT NULL",
            "date": "TEXT NOT NULL",
            "owner": "TEXT NOT NULL",
            "person": "TEXT NOT NULL",
            "state": "TEXT NOT NULL",
            "amount": "INTEGER NOT NULL",
            "rule": "TEXT NOT NULL",
            "basis": "TEXT NOT NULL",
            "eventId": "TEXT",
            "rulesetVersion": "INTEGER NOT NULL",
        },
        key=("worldId", "number"),
        references=(("worldId", "rpg_worlds"), ("eventId", "rpg_events")),
    ),
}
PROJECTIONS = ("rpg_states", "rpg_memories", "rpg_changes")
