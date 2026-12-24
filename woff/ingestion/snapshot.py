"""Acquire immutable, generation-verified input for the ingestion pipeline."""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

# One ceiling for every watched source. The largest real file measured so far is
# a 62 KB squadron file, so this only stops input that cannot be a WoFF source.
# It must fit the deferred budget (DependencyRetryPolicy.max_retained_bytes).
MAX_SOURCE_BYTES = 32 * 1024 * 1024


class StatMetadata(Protocol):
    @property
    def st_dev(self) -> int: ...
    @property
    def st_ino(self) -> int: ...
    @property
    def st_size(self) -> int: ...
    @property
    def st_mtime_ns(self) -> int: ...
    @property
    def st_ctime_ns(self) -> int: ...


class SnapshotFailureKind(str, Enum):
    TIMEOUT = "timeout"
    INACCESSIBLE = "inaccessible"
    CHANGED = "changed-generation"
    OVERSIZED = "oversized"


class SnapshotFailure(RuntimeError):
    """A sanitized final acquisition result; source paths/data are omitted."""

    def __init__(self, kind: SnapshotFailureKind, attempts: int) -> None:
        self.kind = kind
        self.attempts = attempts
        super().__init__(f"snapshot acquisition {kind.value} after {attempts} attempts")


@dataclass(frozen=True)
class FileGeneration:
    """Path-observed metadata and digest; changed_ns retains raw path ctime."""

    device: int
    inode: int
    size: int
    modified_ns: int
    changed_ns: int
    digest: str


@dataclass(frozen=True)
class StableFileSnapshot:
    data: bytes
    path: str
    name: str
    generation: FileGeneration
    attempts: int


def digest_expected_bytes(path: str, size: int) -> str:
    """Hash a file whose metadata said ``size`` bytes, without following growth.

    One extra byte makes a longer file differ. The caller compares metadata.
    """
    with open(path, "rb") as source:
        return hashlib.sha256(source.read(size + 1)).hexdigest()


class _GenerationChanged(OSError):
    pass


class _SourceOversized(Exception):
    """The source is above the byte ceiling; waiting would not help."""


class StableSnapshotReader:
    """Require two identical full observations within a fixed attempt budget.

    This detects observable metadata/content changes, not unobservable ABA or
    adversarial timestamp/identity reuse. It does not lock concurrent writers.
    A source above ``MAX_SOURCE_BYTES`` is refused without reading its content,
    and at most one copy of a path's bytes is held between observations.
    """

    def __init__(
        self,
        timeout: float = 3.0,
        interval: float = 0.15,
        *,
        stat: Callable[[str], StatMetadata] = os.stat,
        read: Callable[[str], bytes] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.timeout = timeout
        self.interval = interval
        self._stat = stat
        self._read = read or self._read_verified
        self._sleep = sleep

    @property
    def max_attempts(self) -> int:
        return len(self.retry_delays) + 1

    @property
    def retry_delays(self) -> tuple[float, ...]:
        """Exponential delays capped so their sum never exceeds timeout."""
        remaining = self.timeout
        delay = self.interval
        delays = []
        while remaining > 0:
            bounded = min(delay, remaining)
            delays.append(bounded)
            remaining -= bounded
            delay *= 2
        return tuple(delays)

    @staticmethod
    def _identity(value: StatMetadata) -> tuple[int, int, int, int, int]:
        return (
            int(value.st_dev), int(value.st_ino), int(value.st_size),
            int(value.st_mtime_ns), int(value.st_ctime_ns),
        )

    @classmethod
    def _cross_identity(cls, value: StatMetadata) -> tuple[int, int, int, int, int]:
        """Comparable path/descriptor fields, separate from exported metadata."""
        identity = cls._identity(value)
        if os.name == "nt":
            # Windows CPython 3.12+ path ctime is creation time while fstat
            # may report change time. Birthtime is comparable across both;
            # 3.10/3.11 lack it and expose creation time through ctime instead.
            return (*identity[:4], int(getattr(value, "st_birthtime_ns", value.st_ctime_ns)))
        return identity

    @staticmethod
    def _require_supported_size(value: StatMetadata) -> None:
        if value.st_size > MAX_SOURCE_BYTES:
            raise _SourceOversized()

    def _read_verified(self, path: str) -> bytes:
        with open(path, "rb") as source:
            before = os.fstat(source.fileno())
            self._require_supported_size(before)
            # One extra byte reveals growth without following it.
            data = source.read(before.st_size + 1)
            after = os.fstat(source.fileno())
        current = self._stat(path)
        if not (
            self._identity(before) == self._identity(after)
            and self._cross_identity(before) == self._cross_identity(after)
            == self._cross_identity(current)
            and len(data) == before.st_size
        ):
            raise _GenerationChanged()
        return data

    def _observe(self, path: str) -> tuple[FileGeneration, bytes]:
        metadata = self._stat(path)
        self._require_supported_size(metadata)
        data = self._read(path)
        current = self._stat(path)
        if (
            self._identity(metadata) != self._identity(current)
            or len(data) != metadata.st_size
        ):
            raise _GenerationChanged()
        generation = FileGeneration(
            *self._identity(current), hashlib.sha256(data).hexdigest()
        )
        return generation, data

    def iter_stable(self, paths: Iterable[str]) -> Iterator[StableFileSnapshot]:
        """Yield each path once it is stable, sharing one wait per round.

        The attempt budget covers the whole batch, so the waiting time does not
        grow with the number of files. Paths can be yielded out of order.
        ``SnapshotFailure`` is raised if any path never settles or is oversized.
        """
        pending: dict[str, FileGeneration | None] = dict.fromkeys(paths)
        final_kind = SnapshotFailureKind.TIMEOUT
        delays = self.retry_delays
        attempts = len(delays) + 1
        for attempt in range(1, attempts + 1):
            for path, previous in list(pending.items()):
                try:
                    generation, data = self._observe(path)
                except _SourceOversized:
                    raise SnapshotFailure(
                        SnapshotFailureKind.OVERSIZED, attempt
                    ) from None
                except _GenerationChanged:
                    pending[path] = None
                    final_kind = SnapshotFailureKind.CHANGED
                    continue
                except OSError:
                    pending[path] = None
                    final_kind = SnapshotFailureKind.INACCESSIBLE
                    continue
                if not data:
                    pending[path] = None
                    final_kind = SnapshotFailureKind.TIMEOUT
                elif previous == generation:
                    del pending[path]
                    yield StableFileSnapshot(
                        data=data,
                        path=path,
                        name=Path(path).name,
                        generation=generation,
                        attempts=attempt,
                    )
                else:
                    pending[path] = generation
                    final_kind = SnapshotFailureKind.CHANGED
            if not pending:
                return
            if attempt < attempts:
                self._sleep(delays[attempt - 1])
        raise SnapshotFailure(final_kind, attempts)

    def acquire(self, path: str) -> StableFileSnapshot:
        previous: FileGeneration | None = None
        final_kind = SnapshotFailureKind.TIMEOUT
        delays = self.retry_delays
        attempts = len(delays) + 1
        for attempt in range(1, attempts + 1):
            try:
                generation, data = self._observe(path)
                if not data:
                    previous = None
                    final_kind = SnapshotFailureKind.TIMEOUT
                elif previous == generation:
                    return StableFileSnapshot(
                        data=data,
                        path=path,
                        name=Path(path).name,
                        generation=generation,
                        attempts=attempt,
                    )
                else:
                    previous = generation
                    final_kind = SnapshotFailureKind.CHANGED
            except _SourceOversized:
                raise SnapshotFailure(
                    SnapshotFailureKind.OVERSIZED, attempt
                ) from None
            except _GenerationChanged:
                previous = None
                final_kind = SnapshotFailureKind.CHANGED
            except (FileNotFoundError, PermissionError, OSError):
                previous = None
                final_kind = SnapshotFailureKind.INACCESSIBLE
            data = b""  # do not hold this copy while the next one is read
            if attempt < attempts:
                self._sleep(delays[attempt - 1])
        raise SnapshotFailure(final_kind, attempts)
