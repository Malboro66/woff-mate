#!/usr/bin/env python3
"""Validate complete Scratchpad generations before replacing squadron catalog rows.

Payloads are stored as the exact decoded bytes.
"""
from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .decode.common import HEX_DIGITS, unscramble
from .ingestion.snapshot import SnapshotFailure, StableSnapshotReader

if TYPE_CHECKING:
    from .database import DatabaseManager

log = logging.getLogger("WoFFWatch")

# Conservative provisional floor for opaque decoded data. A one-byte prefix is
# never authoritative. No stronger structural claims are made without a
# validated Scratchpad format; see the Issue #98 contract note.
_MIN_DECODED_BYTES = 2

# All files of a batch are held until the last one is accepted. The largest
# real folder measured so far has 517 files of about 60 KB, some 32 MB.
_MAX_BATCH_BYTES = 256 * 1024 * 1024

# Identifies the folder of the last committed batch and its files by name, size
# and time. Raise the version when admission or decoding changes, so every file
# is read again.
_CATALOGED_FILES_KEY = "squadron_catalog_files:v1"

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
    payload: bytes


def _listing_digest(folder: str, files: dict[str, tuple[int, int]]) -> str:
    """Return one digest for a folder and its {filename: (size, mtime_ns)}."""
    digest = hashlib.sha256()
    digest.update(os.path.normcase(os.path.abspath(folder)).encode("utf-8", "surrogatepass"))
    for filename, (size, modified_ns) in sorted(files.items()):
        digest.update(f"\0{filename}\0{size}\0{modified_ns}".encode())
    return digest.hexdigest()


def _is_cataloged(conn: sqlite3.Connection, digest: str, filenames: Iterable[str]) -> bool:
    """Tell whether this listing is the last one and all its rows still exist."""
    remembered = conn.execute(
        "SELECT value FROM meta WHERE key = ?", (_CATALOGED_FILES_KEY,)
    ).fetchone()
    if remembered is None or remembered[0] != digest:
        return False
    stored = {
        row[0]
        for row in conn.execute(
            "SELECT source_file FROM squadrons WHERE typeof(raw_data) = 'blob'"
        )
    }
    return stored.issuperset(filenames)


def _decode_validated(encoded: bytes) -> bytes:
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
    return bytes(decoded)


def catalog_squadrons(
    scratchpad_dir: str,
    db_manager: DatabaseManager,
    *,
    reader: StableSnapshotReader | None = None,
) -> None:
    """All-or-nothing per selected .txt batch; rejected input retains every row.

    Snapshot acquisition has one bounded retry budget for the whole batch. No catalog entries are
    persisted until every selected file supplies one validated generation.
    Files whose name, size and modification time match the last committed
    batch are not read again.
    Reprocessing identical values performs no SQL UPDATE. The caller owns
    ``db_manager`` and closes it.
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
    listing: dict[str, tuple[int, int]] = {}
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
        listing[filename] = (metadata.st_size, metadata.st_mtime_ns)

    if not paths:
        return
    if sum(size for size, _ in listing.values()) > _MAX_BATCH_BYTES:
        log.warning("squadron-catalog batch rejected: oversized")
        return
    try:
        with db_manager.transaction() as conn:
            unchanged = _is_cataloged(
                conn, _listing_digest(scratchpad_dir, listing), listing
            )
    except sqlite3.Error:
        log.error("squadron-catalog batch rejected: sqlite-read")
        return
    if unchanged:
        log.info("squadron-catalog unchanged: %d files", len(paths))
        return

    entries: list[_CatalogEntry] = []
    batch_bytes = 0
    try:
        for observed in snapshots.iter_stable(paths):
            batch_bytes += len(observed.data)
            if batch_bytes > _MAX_BATCH_BYTES:
                raise _RejectedGeneration("oversized")
            filename = paths[observed.path]
            # Remember the generation that was read, not the one listed above.
            listing[filename] = (
                observed.generation.size,
                observed.generation.modified_ns,
            )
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

    try:
        # Take the write lock before the preflight reads. A deferred
        # transaction fails at once if another connection commits
        # between those reads and the first write.
        with db_manager.transaction(immediate=True) as conn:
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
                if not isinstance(previous, bytes):
                    raise _RejectedGeneration("unsupported-stored")
                if previous and len(entry.payload) < len(previous):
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
                    (entry.squad_id, entry.squad_id, entry.payload, entry.filename),
                )
                changes += cursor.rowcount
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (_CATALOGED_FILES_KEY, _listing_digest(scratchpad_dir, listing)),
            )
    except _RejectedGeneration as exc:
        log.warning("squadron-catalog batch rejected: %s", exc.kind)
        return
    except sqlite3.Error:
        log.error("squadron-catalog batch rejected: sqlite-write")
        return

    log.info("squadron-catalog committed %d changed rows", changes)
