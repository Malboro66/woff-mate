#!/usr/bin/env python3
"""Validate complete Scratchpad generations before replacing squadron catalog rows.

Issue #98: this is input-preservation only. Connection centralization belongs
to #29; TEXT-to-BLOB representation/migration belongs to #46.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from typing import Optional

from .decode.common import HEX_DIGITS, unscramble
from .ingestion.snapshot import SnapshotFailure, StableSnapshotReader

log = logging.getLogger("WoFFWatch")

# Conservative provisional floor for opaque decoded data. A one-byte prefix is
# never authoritative. No stronger structural claims are made without a
# validated Scratchpad format; see the Issue #98 contract note.
_MIN_DECODED_BYTES = 2

# Encoded shape shared by all 504 real Scratchpad files examined for Issue #98:
# tokens of one or two uppercase hex digits, each ended by one byte in
# 0x80-0xFF, with CR/LF ignored. The shared decoder stays more permissive for
# its other callers. Classes: h = hex digit, s = separator, ? = anything else.
_SHAPE_CLASSES = bytes(
    ord("h") if byte in HEX_DIGITS else ord("s") if byte >= 0x80 else ord("?")
    for byte in range(256)
)


class _RejectedGeneration(ValueError):
    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


@dataclass(frozen=True)
class _CatalogEntry:
    squad_id: str
    filename: str
    raw_hex: str


def _decode_validated(encoded: bytes) -> str:
    """Decode a payload only when it has the encoded shape seen in real files."""
    shape = encoded.translate(_SHAPE_CLASSES, b"\r\n")
    if not shape:
        raise _RejectedGeneration("empty")
    if (
        b"?" in shape  # byte outside the observed alphabet
        or b"hhh" in shape  # token longer than two digits
        or shape.startswith(b"s")  # empty first token
        or b"ss" in shape  # empty token
    ):
        raise _RejectedGeneration("unsupported")
    if not shape.endswith(b"s"):
        raise _RejectedGeneration("truncated")
    decoded = unscramble(encoded)
    if len(decoded) < _MIN_DECODED_BYTES:
        raise _RejectedGeneration("truncated")
    return decoded.hex()


def catalog_squadrons(
    scratchpad_dir: str,
    db_path: str,
    *,
    reader: Optional[StableSnapshotReader] = None,
) -> None:
    """All-or-nothing per selected .txt batch; rejected input retains every row.

    Snapshot acquisition has one bounded retry budget for the whole batch. No catalog entries are
    persisted until every selected file supplies one validated generation.
    Reprocessing identical values performs no SQL UPDATE. Existing separate
    connection ownership is intentionally deferred to Issue #29.
    """
    if not os.path.isdir(scratchpad_dir):
        log.warning("squadron-catalog skipped: inaccessible-directory")
        return

    try:
        filenames = sorted(
            filename for filename in os.listdir(scratchpad_dir)
            if filename.lower().endswith(".txt")
        )
    except OSError:
        log.warning("squadron-catalog rejected: inaccessible-directory")
        return

    snapshots = reader if reader is not None else StableSnapshotReader()
    paths: dict[str, str] = {}
    for filename in filenames:
        try:
            filename.encode("utf-8")
        except UnicodeEncodeError:
            # SQLite cannot store a name that holds a lone surrogate.
            log.warning("squadron-catalog batch rejected: unsupported-name")
            return
        path = os.path.join(scratchpad_dir, filename)
        try:
            metadata = os.lstat(path)
        except OSError:
            log.warning("squadron-catalog batch rejected: inaccessible-file")
            return
        if not stat.S_ISREG(metadata.st_mode):
            log.warning("squadron-catalog batch rejected: unsupported-file")
            return
        if metadata.st_size == 0:
            log.warning("squadron-catalog batch rejected: empty")
            return
        paths[path] = filename

    entries: list[_CatalogEntry] = []
    try:
        for observed in snapshots.iter_stable(paths):
            filename = paths[observed.path]
            entries.append(
                _CatalogEntry(
                    os.path.splitext(filename)[0],
                    filename,
                    _decode_validated(observed.data),
                )
            )
    except SnapshotFailure as exc:
        log.warning("squadron-catalog batch rejected: snapshot-%s", exc.kind.value)
        return
    except _RejectedGeneration as exc:
        log.warning("squadron-catalog batch rejected: %s", exc.kind)
        return

    if not entries:
        return

    try:
        with closing(sqlite3.connect(db_path)) as conn:
            try:
                # Take the write lock before the preflight reads. A deferred
                # transaction fails at once if another connection commits
                # between those reads and the first write.
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS squadrons ("
                    "id TEXT PRIMARY KEY, name TEXT, raw_data TEXT, source_file TEXT)"
                )
                # Preflight every selected replacement before changing any rows.
                # Consistency across reads alone cannot establish that a stable
                # payload is complete. Retain a longer stored generation until
                # a verified format contract can authorize intentional shrinkage.
                for entry in entries:
                    existing = conn.execute(
                        "SELECT raw_data FROM squadrons WHERE id = ?",
                        (entry.squad_id,),
                    ).fetchone()
                    if existing is None or existing[0] is None:
                        continue
                    previous = existing[0]
                    if not isinstance(previous, str):
                        raise _RejectedGeneration("unsupported-stored")
                    if previous and len(entry.raw_hex) < len(previous):
                        raise _RejectedGeneration("shorter-than-stored")

                changes = 0
                for entry in entries:
                    cursor = conn.execute(
                        "INSERT INTO squadrons (id, name, raw_data, source_file) "
                        "VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(id) DO UPDATE SET "
                        "name=excluded.name, raw_data=excluded.raw_data, "
                        "source_file=excluded.source_file "
                        "WHERE squadrons.name IS NOT excluded.name "
                        "OR squadrons.raw_data IS NOT excluded.raw_data "
                        "OR squadrons.source_file IS NOT excluded.source_file",
                        (entry.squad_id, entry.squad_id, entry.raw_hex, entry.filename),
                    )
                    changes += cursor.rowcount
                conn.commit()
            except (sqlite3.Error, _RejectedGeneration):
                conn.rollback()
                raise
    except _RejectedGeneration as exc:
        log.warning("squadron-catalog batch rejected: %s", exc.kind)
        return
    except sqlite3.Error:
        log.error("squadron-catalog batch rejected: sqlite-write")
        return

    log.info("squadron-catalog committed %d changed rows", changes)
