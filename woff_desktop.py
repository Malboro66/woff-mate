#!/usr/bin/env python3
"""Experimental desktop window over the local WoFF Mate database, read-only.

Run from the repository root, after ``woff-watchdog`` has imported a career:
``python woff_desktop.py --config config.json``.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from typing import Optional

from woff.career_queries import CONTRACT, CareerQueries
from woff.career_views import CareerNotes
from woff.command_contract import ExitCode, emit_diagnostic
from woff.p0_desktop.fixtures import CareerOption, ReportsView, Snapshot
from woff.ui_contracts import (
    Completeness, FieldValue, Freshness, PilotId, ScreenState, SnapshotEnvelope, SnapshotReason,
    SourceAuthority, UnavailableReason,
)
from woff_query import QueryConfigurationError, connect_db, get_db_path


class DatabasePresentation:
    """What the window asks for, answered by the application queries on every request."""

    def __init__(self, queries: CareerQueries) -> None:
        self._queries = queries
        self.careers = tuple(
            CareerOption(career.pilot_id, career.display_name, career.source_slot, career.service,
                         career.squadron)
            for career in queries.careers())

    def notes(self, career_id: PilotId) -> CareerNotes:
        return self._queries.notes(career_id)

    def snapshot(self, screen: str, career_id: Optional[PilotId],
                 state: str = "ready") -> tuple[str, Snapshot]:
        if screen == "SYS-01":
            return "live", self._queries.status()
        if screen == "RPT-01":
            return "live", _no_reports(career_id)
        query = {
            "OPR-01": self._queries.operations, "DOS-01": self._queries.dossier,
            "MIS-01": self._queries.missions, "SQD-01": self._queries.squadron,
            "JRN-01": self._queries.diary,
        }[screen]
        return "live", query(career_id)


def _no_reports(career_id: Optional[PilotId]) -> ReportsView:
    """The database keeps no reports, so this view has no source for any career."""
    return ReportsView(SnapshotEnvelope(
        state=ScreenState.MISSING, reason=SnapshotReason.SOURCE_MISSING,
        observed_at=FieldValue.unavailable(UnavailableReason.UNKNOWN), freshness=Freshness.UNKNOWN,
        freshness_policy=FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED),
        source_authority=SourceAuthority.APPLICATION_QUERY, contract_version=CONTRACT,
        completeness=Completeness.COMPLETE, warnings=(), unavailable_fields=(), failure=None,
    ), career_id, ())


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="WoFF Mate desktop - view the careers of the local database, read-only")
    parser.add_argument("--config", default="config.json", help="Path to config.json")
    parser.add_argument("--db", default=None, help="Direct path to the SQLite database")
    parser.add_argument("--smoke", action="store_true", help="Open and close the window, then exit")
    args = parser.parse_args(argv)
    try:
        path = get_db_path(args.config, args.db)
        presentation = DatabasePresentation(CareerQueries(lambda: connect_db(path)))
    except (QueryConfigurationError, FileNotFoundError) as error:
        emit_diagnostic(f"[ERROR] {error}")
        return int(ExitCode.USAGE_ERROR)
    except (sqlite3.Error, ValueError) as error:
        emit_diagnostic(f"[ERROR] Could not read the careers of the database: {error}")
        return int(ExitCode.RUNTIME_ERROR)
    if not presentation.careers:
        emit_diagnostic("[ERROR] The database has no career yet. Run woff-watchdog first.")
        return int(ExitCode.USAGE_ERROR)
    try:
        from PySide6.QtWidgets import QApplication
        from woff.p0_desktop.window import P0Window
    except ImportError:
        emit_diagnostic('[ERROR] The window needs PySide6. Run: pip install -e ".[ui]"')
        return int(ExitCode.USAGE_ERROR)
    app = QApplication(sys.argv[:1])
    window = P0Window(live=presentation)
    window.fit_to_screen()
    window.show()
    if args.smoke:
        app.processEvents()
        window.close()
        return int(ExitCode.SUCCESS)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
