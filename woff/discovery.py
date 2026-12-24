#!/usr/bin/env python3
"""
Módulo de Descoberta (discovery.py)
══════════════════════════════════════════════════════════════════
Responsável por registar ficheiros detetados pelo watchdog.

O conteúdo bruto só é registado para nomes de ficheiro WoFF explicitamente
aprovados. Ficheiros desconhecidos recebem apenas metadados, mesmo quando usam
uma extensão de texto suportada.

Usado no modo --discover para ajudar a conhecer a estrutura real dos
ficheiros gerados pelo WoFF antes de refinar os parsers.

Procedimento de utilização:
  1. Executar: python woff_watchdog.py --discover
  2. Jogar uma missão completa no WoFF
  3. Analisar o ficheiro 'woff_discovery.log' para ver os ficheiros gerados
     e os segmentos anteriores, 'woff_discovery.log.1' a '.4'
  4. Atualizar os parsers com base no que for encontrado

Limites: 2 MiB por segmento e 10 MiB no total; ao atingir o total, o segmento
mais antigo é removido. Um preview igual ao anterior do mesmo ficheiro só é
escrito uma vez por segmento e por sessão.
══════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import hashlib
import logging
import ntpath
import os
import re
import stat
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from re import Pattern

log = logging.getLogger("WoFFWatch")


# Raw preview is opt-in by known WoFF-generated filename, never by extension
# alone. Unknown files are metadata-only so discovery cannot accidentally copy
# activation/license material or unrelated local text into its log.
PREVIEW_ALLOWED_PATTERNS: tuple[Pattern[str], ...] = (
    re.compile(r"^mission\.log$", re.IGNORECASE),
    re.compile(r"^pilot\d+(?:log|claims|squads|dossier)\.txt$", re.IGNORECASE),
)


def is_preview_allowed(path: str | Path) -> bool:
    """Return True only for explicitly approved WoFF-generated filenames."""
    name = ntpath.basename(str(path).replace("/", "\\"))
    return any(pattern.fullmatch(name) for pattern in PREVIEW_ALLOWED_PATTERNS)


# Every discovery segment starts with this text. It is also how an existing file
# is recognised as ours before it may be rotated or removed.
_SESSION_TITLE = "DISCOVERY SESSION"
# Logs written before the messages were in English must still be recognised.
_LEGACY_SESSION_TITLE = "SESSÃO DE DESCOBERTA"
_HEADER_RULE = "═" * 60
_EVENT_BOUNDARY = re.compile(rb"\n\[\d{4}-\d\d-\d\dT[^\]\r\n]{8,40}\] Evento?: ")
_OLDEST_REMOVED = (
    "\n[STORAGE LIMIT] The oldest records were removed "
    "to respect the total limit.\n"
)


def _encode(text: str) -> bytes:
    return text.replace("\n", os.linesep).encode("utf-8", errors="backslashreplace")


def _is_discovery_log(path: Path) -> bool:
    """Accept a missing, empty or recognisable discovery segment only.

    A process that dies during its first write leaves only the beginning of the
    header. That exact prefix is accepted; any other content is not ours.
    """
    if not path.exists():
        return True
    if not path.is_file():
        return False
    with open(path, "rb") as source:
        start = source.read(512)
    return _is_interrupted_header(start) or any(
        title.encode("utf-8") in start
        for title in (_SESSION_TITLE, _LEGACY_SESSION_TITLE)
    )


def _is_interrupted_header(content: bytes) -> bool:
    """Tell whether ``content`` is only the beginning of our own header."""
    return any(
        _encode(f"\n{_HEADER_RULE}\n{title}").startswith(content)
        for title in (_SESSION_TITLE, _LEGACY_SESSION_TITLE)
    )


def _opener_with_mode_of(previous: Path) -> Callable[[str, int], int]:
    """Create a file with the POSIX mode of ``previous``, never wider meanwhile.

    The owner can always read and write it. On Windows only the folder decides
    who can open the new file.
    """
    mode = stat.S_IMODE(previous.stat().st_mode) | stat.S_IRUSR | stat.S_IWUSR

    def opener(path: str, flags: int) -> int:
        descriptor = os.open(path, flags, mode)
        if sys.platform != "win32":
            try:
                os.fchmod(descriptor, mode)  # The umask may have removed bits.
            except BaseException:
                os.close(descriptor)
                raise
        return descriptor

    return opener


class DiscoveryLogger:
    """Regista eventos WoFF e previews somente para ficheiros aprovados.

    O registo ocupa no máximo ``MAX_FILE_BYTES * (BACKUP_COUNT + 1)`` bytes: o
    ficheiro ativo e os segmentos ``.1`` (mais recente) a ``.N``. Cada registo
    é escrito inteiro num único segmento.

    Em POSIX, um segmento novo recebe as permissões do anterior. No Windows, a
    ACL do ficheiro anterior não é copiada: o ficheiro novo herda a da pasta,
    pelo que o acesso deve ser restringido na pasta e não só no ficheiro.
    """

    PREVIEW_LIMIT = 12_000  # caracteres máximos a registar por ficheiro
    MAX_FILE_BYTES = 2 * 1024 * 1024
    BACKUP_COUNT = 4

    def __init__(self, log_path: str):
        self.log_path = Path(log_path)
        self._active = self.log_path
        self._lock = threading.Lock()
        # Preview digest and record time per source, for the active segment only.
        self._logged_previews: dict[str, tuple[bytes, str]] = {}
        self._oldest_removed = False
        self._omitted_events = 0
        self._omission_warned = False
        limits = (
            f"preview up to {self.PREVIEW_LIMIT} characters per file; "
            f"up to {self.MAX_FILE_BYTES} bytes per segment and "
            f"{self.MAX_FILE_BYTES * (self.BACKUP_COUNT + 1)} bytes in total "
            f"({self.BACKUP_COUNT + 1} segments)"
        )
        # Written with the first record that fits, so no event joins an old session.
        self._pending_session = f"\nLimits: {limits}"
        self.enabled = False

        try:
            # Rotation must rename the real file, never a link that points to it.
            self._active = self.log_path.resolve()
            auxiliary = (*self._backups(), self._temporary())
            for segment in (self._active, *auxiliary):
                if segment in auxiliary and segment.is_symlink():
                    problem = "is a link"
                elif not _is_discovery_log(segment):
                    problem = "already exists and is not a discovery log"
                else:
                    continue
                log.error(
                    "Discovery mode is not recording: %s %s. Move that file or "
                    "change discovery_log_path.",
                    segment, problem,
                )
                return
            if self._active.exists() and self._active.stat().st_size < 512:
                if _is_interrupted_header(self._active.read_bytes()):
                    # Appending after it would hide it from the next start.
                    os.truncate(self._active, 0)
            with self._lock:
                started = self._append(lambda _: "")
        except OSError as error:
            # Discovery is optional: it must never stop ingestion from starting.
            log.error(
                "Discovery mode is not recording: could not open the log (%s). Close "
                "programs that use %s or the numbered segments and restart.",
                error, self._active,
            )
            return

        self.enabled = True
        if started:
            log.info(f"Discovery mode active — log: {self.log_path} ({limits})")
        else:
            self._omitted_events = 0  # Only the header was held back, not an event.

    def log_file(self, path: str, event_type: str):
        """Regista metadados e, quando permitido, preview local do conteúdo."""
        if not self.enabled:
            return
        try:
            p = Path(path)
            size = p.stat().st_size if p.exists() else 0
            now = datetime.now().isoformat()
            metadata = (
                f"\n[{now}] Event: {event_type.upper()}\n"
                f"File: {path}\n"
                f"Size: {size} bytes | Extension: {p.suffix.lower()}\n"
            )
            content = None
            note = ""
            if size > 0 and size < 1_000_000 and is_preview_allowed(p):
                try:
                    with open(p, encoding="utf-8", errors="replace") as src:
                        content = src.read(self.PREVIEW_LIMIT)
                except Exception as e:  # noqa: BLE001 - the record says the content could not be read
                    note = f"Could not read content: {e}\n"
            elif size >= 1_000_000:
                note = "[File too large — no preview]\n"
            elif size > 0:
                note = "[Preview blocked by the privacy policy]\n"
            else:
                note = "[Empty file — no preview]\n"

            key = os.path.normcase(path)
            digest = (
                hashlib.sha256(content.encode("utf-8")).digest()
                if content is not None else None
            )

            def render(omit_preview: bool) -> str:
                if content is None:
                    return metadata + note
                previous = self._logged_previews.get(key)
                if previous is not None and previous[0] == digest:
                    return metadata + (
                        f"[Preview unchanged — same as the record of {previous[1]}]\n"
                    )
                if omit_preview:
                    return metadata + (
                        "[Preview omitted — does not fit the segment limit]\n"
                    )
                return metadata + (
                    f"{'─'*40} Content "
                    f"({min(size, self.PREVIEW_LIMIT)}/{size}B) {'─'*10}\n"
                    f"{content}\n{'─'*60}\n"
                )

            with self._lock:
                if not self._append(render):
                    return
                if digest is None:
                    self._logged_previews.pop(key, None)
                elif self._logged_previews.get(key, (None,))[0] != digest:
                    self._logged_previews[key] = (digest, now)

            log.info(f"[DISCOVER] {event_type}: {p.name} ({size}B)")

        except Exception as e:  # noqa: BLE001 - the discovery log must not stop the monitoring
            log.error(f"Discovery log error: {e}")

    def _backups(self) -> list[Path]:
        return [
            self._active.with_name(f"{self._active.name}.{number}")
            for number in range(1, self.BACKUP_COUNT + 1)
        ]

    def _temporary(self) -> Path:
        return self._active.with_name(f"{self._active.name}.tmp")

    @staticmethod
    def _header(detail: str = "") -> str:
        return (
            f"\n{_HEADER_RULE}\n{_SESSION_TITLE} — {datetime.now().isoformat()}"
            f"{detail}\n{_HEADER_RULE}\n"
        )

    def _append(self, render: Callable[[bool], str]) -> bool:
        """Write one whole record within budget. The caller holds the lock."""
        size = self._active.stat().st_size if self._active.exists() else 0
        if size == 0:
            self._logged_previews.clear()
        data = self._compose(render, size, omit_preview=False)
        if size and size + len(data) > self.MAX_FILE_BYTES:
            try:
                self._rotate(size)
            except OSError as error:
                return self._omit(f"the log could not be rotated ({error})")
            size = 0
            # The new segment must not refer to a preview kept in another one.
            self._logged_previews.clear()
            data = self._compose(render, size, omit_preview=False)
        if size + len(data) > self.MAX_FILE_BYTES:
            data = self._compose(render, size, omit_preview=True)
        if size + len(data) > self.MAX_FILE_BYTES:
            return self._omit("the record does not fit in one segment")

        try:
            self._write(data)
        except OSError:
            self._omitted_events += 1
            raise
        self._oldest_removed = False
        self._omitted_events = 0
        self._omission_warned = False
        self._pending_session = ""
        return True

    def _compose(
        self, render: Callable[[bool], str], size: int, *, omit_preview: bool,
    ) -> bytes:
        detail = self._pending_session or (" (continued)" if size == 0 else "")
        # The header must stay first: it identifies the segment.
        header = self._header(detail) if detail else ""
        notices = _OLDEST_REMOVED if self._oldest_removed else ""
        if self._omitted_events:
            notices += (
                f"\n[INCOMPLETE RECORD] {self._omitted_events} event(s) not "
                "recorded before this point.\n"
            )
        return _encode(header + notices + render(omit_preview))

    def _write(self, data: bytes) -> None:
        opener = None
        if not self._active.exists():
            previous = next((path for path in self._backups() if path.exists()), None)
            if previous is not None:
                opener = _opener_with_mode_of(previous)
        with open(self._active, "ab", buffering=0, opener=opener) as target:
            start = target.seek(0, os.SEEK_END)
            try:
                if target.write(data) != len(data):
                    raise OSError("incomplete write to the discovery log")
            except BaseException:
                target.truncate(start)
                raise

    def _omit(self, reason: str) -> bool:
        self._omitted_events += 1
        if not self._omission_warned:
            self._omission_warned = True
            log.warning(
                "Discovery log: events not recorded because %s. Close programs "
                "that use %s; recording resumes when possible.",
                reason, self._active,
            )
        return False

    def _rotate(self, size: int) -> None:
        """Move the active segment to ``.1``, dropping the oldest if needed.

        An interrupted rotation leaves a gap that the next attempt reuses, so a
        retry never removes a second segment.
        """
        if size > self.MAX_FILE_BYTES:
            self._trim_active(size)
        backups = self._backups()
        free = next((i for i, path in enumerate(backups) if not path.exists()), None)
        if free is None:
            free = len(backups) - 1
            backups[free].unlink()
            self._warn_oldest_removed()
        for index in range(free, 0, -1):
            os.replace(backups[index - 1], backups[index])
        os.replace(self._active, backups[0])

    def _trim_active(self, size: int) -> None:
        """Trim a log written before the limit existed to its newest records.

        The copy replaces the log only once complete, so a process that dies here
        leaves the original intact and the next start replaces the leftover.
        """
        header = _encode(self._header(" (trimmed)") + _OLDEST_REMOVED)
        with open(self._active, "rb") as source:
            source.seek(size - (self.MAX_FILE_BYTES - len(header)))
            tail = source.read(self.MAX_FILE_BYTES - len(header))
        boundary = _EVENT_BOUNDARY.search(tail)
        kept = tail[boundary.start():] if boundary else b""
        temporary = self._temporary()
        if temporary.is_symlink() or not _is_discovery_log(temporary):
            raise OSError(f"{temporary} is a link or is not a discovery log")
        temporary.unlink(missing_ok=True)
        # Exclusive creation: a file or link that appears now is never followed.
        target = open(temporary, "xb", opener=_opener_with_mode_of(self._active))
        try:
            with target:
                target.write(header + kept)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, self._active)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        self._warn_oldest_removed()

    def _warn_oldest_removed(self) -> None:
        self._oldest_removed = True
        log.warning(
            "Discovery log reached the limit of %d bytes: the oldest records "
            "were removed. To keep the others, stop discovery mode "
            "and copy %s and the numbered segments to another folder.",
            self.MAX_FILE_BYTES * (self.BACKUP_COUNT + 1), self._active,
        )
