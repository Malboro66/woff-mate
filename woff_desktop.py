#!/usr/bin/env python3
"""Experimental desktop window over the local WoFF Mate database, read-only.

Run from the repository root, after ``woff-watchdog`` has imported a career:
``python woff_desktop.py --config config.json``.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from dataclasses import fields
from datetime import date, timedelta
from pathlib import Path

from woff.campaign_map import CampaignGeography
from woff.career_queries import CONTRACT, CareerQueries
from woff.career_views import (
    AceStanding,
    CampaignMap,
    CampaignPlace,
    CareerFigures,
    CareerNotes,
    CareerStory,
    ClaimsBook,
    DaysWithoutFlying,
    DossierPictures,
    Memorial,
    MissionReport,
    PilotPapers,
    ServiceRecord,
    SquadronGap,
    SquadronPeriod,
    WarWeek,
)
from woff.command_contract import ExitCode, emit_diagnostic
from woff.p0_desktop.fixtures import CareerOption, ReportSummary, ReportsView, Snapshot
from woff.pilot_pictures import PilotPictures
from woff.squadron_history import SquadronHistory, find_campaign_data
from woff.ui_contracts import (
    Completeness,
    FieldValue,
    Freshness,
    MissionId,
    PilotId,
    ScreenState,
    SnapshotEnvelope,
    SnapshotReason,
    SourceAuthority,
    UnavailableReason,
)
from woff.war_news import WarNews
from woff.weather_calendar import WeatherCalendar
from woff_query import QueryConfigurationError, connect_db, get_db_path, get_watch_paths


class DatabasePresentation:
    """What the window asks for, answered by the application queries on every request."""

    def __init__(self, queries: CareerQueries, history: SquadronHistory | None = None,
                 pictures: PilotPictures | None = None,
                 geography: CampaignGeography | None = None,
                 weather: WeatherCalendar | None = None, news: WarNews | None = None) -> None:
        self._queries = queries
        self._history = history
        self._pictures = pictures
        self._geography = geography
        self._weather = weather
        self._news = news
        self.careers = self._stored_careers()

    def _stored_careers(self) -> tuple[CareerOption, ...]:
        return tuple(
            CareerOption(career.pilot_id, career.display_name, career.source_slot, career.service,
                         career.squadron)
            for career in self._queries.careers())

    def read_careers(self) -> bool:
        """Read the list again; False, with the earlier list kept, when it has no answer now."""
        try:
            careers = self._stored_careers()
        except (OSError, sqlite3.Error, ValueError):
            return False
        self.careers = careers or self.careers
        return True

    def facts(self, career_id: PilotId) -> object:
        """All that the views of one career tell, to compare; not when the record was updated."""
        views = [query(career_id) for query in (
            self._queries.operations, self._queries.dossier, self._queries.missions,
            self._queries.squadron, self._queries.diary)]
        return (self.careers, self.notes(career_id), self._queries.picture_keys(career_id),
                self._queries.squadron_day(career_id), self._queries.days_of_service(career_id), self._queries.leaves(career_id), self.figures(career_id), self.memorial(career_id),
                self.service_record(career_id), self.papers(career_id),
                self._queries.mission_records(career_id), self.story(career_id),
                [(view.envelope.state, view.envelope.reason, view.envelope.warnings,
                  [getattr(view, field.name) for field in fields(view) if field.name != "envelope"])
                 for view in views])

    def notes(self, career_id: PilotId) -> CareerNotes:
        return self._queries.notes(career_id)

    def figures(self, career_id: PilotId) -> CareerFigures | None:
        return self._queries.figures(career_id)

    def memorial(self, career_id: PilotId) -> Memorial | None:
        return self._queries.memorial(career_id)

    def claims_book(self, career_id: PilotId) -> ClaimsBook | None:
        return self._queries.claims_book(career_id)

    def service_record(self, career_id: PilotId) -> ServiceRecord | None:
        return self._queries.service_record(career_id)

    def papers(self, career_id: PilotId) -> PilotPapers | None:
        return self._queries.papers(career_id)

    def campaign_place(self, career_id: PilotId) -> CampaignPlace | None:
        """The day of the career and the last base that the game stated; None without a day."""
        seen = self._queries.squadron_day(career_id)
        if seen is None:
            return None
        record = self._queries.service_record(career_id)
        base = record.postings[0].base.value if record is not None and record.postings else None
        # The region that follows the aerodrome stays in the service record.
        return CampaignPlace((base or "").partition(", ")[0], seen[1])

    def flight_minutes(self, career_id: PilotId) -> Mapping[MissionId, FieldValue[int]]:
        return self._queries.flight_minutes(career_id)

    def ace_standing(self, career_id: PilotId, all_nations: bool) -> AceStanding | SquadronGap:
        if self._history is None:
            return SquadronGap.NO_GAME_FOLDER
        pilot = self._queries.ace_pilot(career_id)
        if pilot is None:
            return SquadronGap.NO_SQUADRON_OR_DATE
        return self._history.ace_standing(pilot, all_nations) or SquadronGap.UNREADABLE

    def war_week(self, career_id: PilotId, starts_on: date | None) -> WarWeek | SquadronGap:
        """The week from that Monday on, never past the day of the career; the newest one without a day."""
        if self._history is None or self._news is None:
            return SquadronGap.NO_GAME_FOLDER
        pilot = self._queries.ace_pilot(career_id)
        if pilot is None:
            return SquadronGap.NO_SQUADRON_OR_DATE
        return self._news.week(pilot, self._queries.fallen_companions(career_id), self._history, starts_on)

    def campaign_map(self, career_id: PilotId) -> CampaignMap | None:
        career = self._queries.campaign_map(career_id)
        return self._geography.complete(career) if career is not None and self._geography is not None else career

    def map_picture(self) -> bytes | None:
        return self._geography.picture() if self._geography is not None else None

    def days_without_flying(self, career_id: PilotId) -> tuple[DaysWithoutFlying, ...]:
        leaves = self._queries.leaves(career_id)
        if self._weather is None:
            return leaves[::-1]
        begins, ends = self._queries.days_of_service(career_id)
        listed, flown = self._queries.days_flown(career_id)
        away = {leave.first + timedelta(days=day) for leave in leaves
                for day in range((leave.last - leave.first).days + 1)}
        weather = self._weather.without_flying(listed, flown | away, begins=begins, ends=ends)
        return tuple(sorted((*leaves, *weather), key=lambda days: (days.first, days.last), reverse=True))

    def story(self, career_id: PilotId) -> CareerStory | None:
        return self._queries.story(career_id)

    def squadron_names(self, career_id: PilotId) -> tuple[str, ...]:
        """The pilots whom the game knows in the service of this career."""
        seen = self._queries.squadron_day(career_id) if self._history is not None else None
        return self._history.pilot_names(seen[0], seen[2]) if self._history is not None and seen else ()

    def flights(self) -> Mapping[MissionId, PilotId] | None:
        return self._queries.flights()

    def mission_records(self, career_id: PilotId) -> object:
        return self._queries.mission_records(career_id)

    def mission_report(self, career_id: PilotId, mission_id: MissionId) -> MissionReport | None:
        return self._queries.mission_report(career_id, mission_id)

    def squadron_period(self, career_id: PilotId) -> SquadronPeriod | SquadronGap:
        if self._history is None:
            return SquadronGap.NO_GAME_FOLDER
        seen = self._queries.squadron_day(career_id)
        return self._history.period(*seen) if seen else SquadronGap.NO_SQUADRON_OR_DATE

    def pictures(self, career_id: PilotId) -> DossierPictures:
        keys = self._queries.picture_keys(career_id) if self._pictures is not None else None
        if self._pictures is None or keys is None:
            return DossierPictures(None, {})
        return self._pictures.read(*keys)

    def medal_pictures(self, career_id: PilotId, names: Sequence[str]) -> Mapping[str, bytes]:
        """The game's pictures of these medals, in the nation of the career."""
        keys = self._queries.picture_keys(career_id) if self._pictures is not None else None
        return self._pictures.read(keys[0], "", names).medals if self._pictures is not None and keys is not None else {}

    def medal_card(self, career_id: PilotId, medal: str) -> bytes | None:
        keys = self._queries.picture_keys(career_id) if self._pictures is not None else None
        return self._pictures.card(keys[0], medal) if self._pictures is not None and keys is not None else None

    def snapshot(self, screen: str, career_id: PilotId | None,
                 state: str = "ready") -> tuple[str, Snapshot]:
        if screen == "SYS-01":
            return "live", self._queries.status()
        if screen == "RPT-01":
            return "live", self._reports(career_id)
        query = {
            "OPR-01": self._queries.operations, "DOS-01": self._queries.dossier,
            "MIS-01": self._queries.missions, "SQD-01": self._queries.squadron,
            "JRN-01": self._queries.diary,
        }[screen]
        return "live", query(career_id)

    def _reports(self, career_id: PilotId | None) -> ReportsView:
        """One report, the career's statistics, once a flight is recorded."""
        envelope = self._queries.dossier(career_id).envelope
        if envelope.state is not ScreenState.READY or career_id is None:
            return ReportsView(envelope, career_id, ())
        figures = self._queries.figures(career_id)
        if figures is not None and not figures.recorded:
            return _no_reports(career_id)
        return ReportsView(envelope, career_id, (ReportSummary(
            "career-statistics", career_id, FieldValue.known("Career statistics"),
            FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED)),))


def database_presentation(path: str, game: Path | None) -> DatabasePresentation:
    """The careers of one database, with what the installed game adds to them."""
    return DatabasePresentation(
        CareerQueries(lambda: connect_db(path)), SquadronHistory(game) if game is not None else None,
        PilotPictures(game) if game is not None else None,
        CampaignGeography(game) if game is not None else None,
        WeatherCalendar(game) if game is not None else None,
        WarNews(game) if game is not None else None)


def _no_reports(career_id: PilotId | None) -> ReportsView:
    """Without a recorded flight there is nothing to report."""
    return ReportsView(SnapshotEnvelope(
        state=ScreenState.MISSING, reason=SnapshotReason.SOURCE_MISSING,
        observed_at=FieldValue.unavailable(UnavailableReason.UNKNOWN), freshness=Freshness.UNKNOWN,
        freshness_policy=FieldValue.unavailable(UnavailableReason.NOT_SUPPLIED),
        source_authority=SourceAuthority.APPLICATION_QUERY, contract_version=CONTRACT,
        completeness=Completeness.COMPLETE, warnings=(), unavailable_fields=(), failure=None,
    ), career_id, ())


def _campaign_data(config: str, game_data: str | None) -> Path | None:
    """The named CampaignData folder, or the one beside the folders watched in config.json."""
    if game_data is not None:
        if not (Path(game_data) / "Squadrons").is_dir():
            raise FileNotFoundError(f"No Squadrons folder in {game_data}")
        return Path(game_data)
    try:
        watched = get_watch_paths(config)
    except (QueryConfigurationError, OSError):
        return None  # get_db_path already reported a config it needed.
    return find_campaign_data(watched)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="WoFF Mate desktop - view the careers of the local database, read-only")
    parser.add_argument("--config", default="config.json", help="Path to config.json")
    parser.add_argument("--db", default=None, help="Direct path to the SQLite database")
    parser.add_argument("--game-data", default=None,
                        help="Path to the simulator's CampaignData folder, only read, for the squadron history and the pictures")
    parser.add_argument("--smoke", action="store_true", help="Open and close the window, then exit")
    args = parser.parse_args(argv)
    try:
        path = get_db_path(args.config, args.db)
        presentation = database_presentation(path, _campaign_data(args.config, args.game_data))
    except (QueryConfigurationError, OSError) as error:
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
