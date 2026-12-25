"""Orders, route and weather of a flight: read from the game's files, stored by flight, migrated."""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from ..config import WatchdogConfig
from ..database import DatabaseManager
from ..models import FlightPlan, RoutePoint
from ..parsers.mission_log_parser import WoFFMissionLogParser
from ..parsers.mission_weather import weather_of_flight
from ..version import SCHEMA_VERSION
from ..woff_watchdog import WoFFWatchdog

ROUTE = ('<Waypoint Type="SearchIntercept" Lat="N50*24\'7.5&quot;" Lon="E2*30\'0&quot;" Alt="400" Time="0:10"/>'
         '<Waypoint Type="Loiter" Lat="N50*15\'0&quot;" Lon="W2*30\'0&quot;" Alt="1312.4" Time="0:21"/>'
         '<Waypoint Type="Turn" Lat="broken" Lon="" Alt="low"/>'
         '<Waypoint Type="Landing" Lat="N50*30\'0&quot;" Lon="E2*30\'0&quot;" Alt="300"/>')
POINTS = (RoutePoint("SearchIntercept", 400, None, 50.402083, 2.5), RoutePoint("Loiter", 1312, 21, 50.25, -2.5),
          RoutePoint("Turn"), RoutePoint("Landing", 300, None, 50.5, 2.5))
ORDERS = "Fictional orders. Hold the line."


def _file(route: str = ROUTE, weather: str = "Flight.xml") -> bytes:
    return (f'<Mission><Params Date="9/21/1916" Time="9:05" Weather="{weather}"/>'
            "<Overview>Fictional orders.\n   Hold the line.\n</Overview>"
            f'<AirFormation SquadName="Sample Squadron"><Route>{route}</Route>'
            '<Unit Type="Scout A" IsPlayer="y"/></AirFormation></Mission>\n').encode()


def _parsed(data: bytes) -> WoFFMissionLogParser:
    parser = WoFFMissionLogParser()
    assert parser.parse_bytes(data, "mission.log") and parser.mission is not None
    return parser


def _record(db: DatabaseManager, data: bytes, weather: str = "") -> bool:
    parser = _parsed(data)
    assert parser.mission is not None
    return db.record_flight(parser.mission, parser.companions, parser.plan(weather))


def _query(path: Path, sql: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(sql).fetchall()


def _cell(inside: str = "", falling: str = "NoRain", south: int = 50, west: int = 2) -> str:
    corners = "".join(f'<Point Lat="N{lat} 0" Lon="E{lon} 0"/>' for lat, lon in (
        (south + 1, west), (south + 1, west + 1), (south, west + 1), (south, west)))
    return f'<WeatherObject precipType="{falling}"><Bounds>{corners}</Bounds>{inside}</WeatherObject>'


def _layer(name: str, lightning: str = "noLightning") -> str:
    return f'<CloudLayer cloudfile="{name}" Lightning="{lightning}"/>'


def _game(tmp_path: Path, weather: str) -> tuple[Path, Path]:
    """The two folders of the installation: the log is one level above the game's own files."""
    mission, sky = tmp_path / "WOFF" / "Logs" / "mission.log", tmp_path / "WOFF" / "Game" / "weather" / "Flight.xml"
    for file in (mission, sky):
        file.parent.mkdir(parents=True, exist_ok=True)
    mission.write_bytes(_file())
    sky.write_text(f"<Weather>{weather}</Weather>")
    os.utime(sky, ns=(10**18, 10**18))
    os.utime(mission, ns=(2 * 10**18, 2 * 10**18))
    return mission, sky


def test_the_parser_keeps_the_orders_and_the_route_of_the_formation() -> None:
    parser = _parsed(_file())
    assert parser.plan("Sleet") == FlightPlan(ORDERS, "Sleet", POINTS)
    assert (parser.weather_file, parser.base()) == ("Flight.xml", (50.5, 2.5))
    assert _parsed(_file(route=ROUTE.split("<Waypoint Type=\"Turn\"")[0])).base() == (50.402083, 2.5)
    plain = ROUTE.replace("SearchIntercept", "searchintercept").replace("Loiter", "loiter").replace("Landing", " LANDING ")
    lower = _parsed(_file(route=plain))
    assert (lower.plan().route, lower.base()) == (POINTS, (50.5, 2.5))
    empty = _parsed(_file(route=""))
    assert (empty.plan().route, empty.base()) == ((), (None, None))


@pytest.mark.parametrize(("inside", "falling", "said"), [
    ("", "NoRain", "Clear sky"),
    (_layer("Cloud_Cirrus.xml"), "NoRain", "High cloud"),
    (_layer("CloudLayer_CumulusHumilis0_8ths.xml"), "NoRain", "Clear sky"),
    (_layer("CloudLayer_CumulusHumilis2_8ths.xml"), "NoRain", "Few clouds"),
    (_layer("CloudLayer_CumulusHumilis4_8ths.xml") + _layer("Cloud_Cirrus.xml"), "NoRain", "Scattered clouds"),
    (_layer("CloudLayer_CumulusHumilis7_8ths.xml"), "NoRain", "Broken cloud"),
    (_layer("CloudLayer_Stratus8_8ths.xml"), "NoRain", "Overcast"),
    (_layer("Cloud_Stratus.xml"), "NoRain", "Cloudy"),
    (_layer("Cloud_GroundFog.xml"), "NoRain", "Fog"),
    (_layer("Cloud_Stratus.xml"), "HeavyRain", "Rain"),
    (_layer("Cloud_Strat_Sleet1000ft.xml"), "HeavyRain", "Sleet"),
    (_layer("Cloud_Strat_Snow1000ft.xml"), "Snow", "Snow"),
    (_layer("Cloud_Stratus.xml"), "Snow", "Snow"),
    (_layer("Cloud_Cumulonimbus.xml", "Lightning"), "HeavyRain", "Thunderstorm"),
])
def test_the_weather_is_that_of_the_place(tmp_path: Path, inside: str, falling: str, said: str) -> None:
    elsewhere = _cell(_layer("Cloud_Elsewhere_Snow.xml"), "Snow", south=51) + _cell(falling="Snow", west=3)
    mission, _ = _game(tmp_path, elsewhere + _cell(inside, falling))
    assert weather_of_flight(str(mission), 2 * 10**18, "Flight.xml", 50.5, 2.5) == said


def test_a_weather_for_every_place_needs_no_cells(tmp_path: Path) -> None:
    mission, _ = _game(tmp_path, f"<BackgroundWeather>{_layer('CloudLayer_CumulusHumilis3_8ths.xml')}</BackgroundWeather>")
    assert weather_of_flight(str(mission), 2 * 10**18, "Flight.xml", 50.5, 2.5) == "Scattered clouds"


def test_the_weather_is_found_when_the_logs_are_inside_the_game_folder(tmp_path: Path) -> None:
    _, sky = _game(tmp_path, _cell(falling="HeavyRain"))
    inside = tmp_path / "WOFF" / "Game" / "Logs" / "mission.log"
    assert sky.parent.parent == inside.parent.parent
    assert weather_of_flight(str(inside), 2 * 10**18, "Flight.xml", 50.5, 2.5) == "Rain"


def test_a_weather_rewritten_while_it_is_read_is_not_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mission, sky = _game(tmp_path, _cell())
    real, asked = os.fstat, []

    def rewritten(descriptor: int) -> os.stat_result:
        before = real(descriptor)
        if not asked:  # The next flight begins between the first look and the reading.
            sky.write_text(f"<Weather>{_cell(falling='Snow')}</Weather>")
        asked.append(descriptor)
        return before

    monkeypatch.setattr("woff.parsers.mission_weather.os.fstat", rewritten)
    assert weather_of_flight(str(mission), 2 * 10**18, "Flight.xml", 50.5, 2.5) == ""


def test_a_weather_that_is_not_certain_stays_unknown(tmp_path: Path) -> None:
    mission, sky = _game(tmp_path, _cell())

    def said(written: int = 2 * 10**18, name: str = "Flight.xml", latitude: float | None = 50.5) -> str:
        return weather_of_flight(str(mission), written, name, latitude, 2.5)

    assert said() == "Clear sky"
    assert said(written=10**18 - 1) == ""  # Prepared for a later flight.
    assert said(latitude=None) == said(latitude=60.5) == ""
    for name in ("", "Missing.xml", "../weather/Flight.xml", "..\\weather\\Flight.xml", "C:Flight.xml", "Flight.txt"):
        assert said(name=name) == "", name
    for content in ("<Weather>", "<!DOCTYPE Weather><Weather/>", "<Weather/>", "\0", "<?xml version='1.0' encoding='none'?><a/>",
                    f"<Weather>{_cell()}{_cell(falling='Snow')}</Weather>",
                    '<Weather><WeatherObject><Bounds><Point Lat="50" Lon="E2 0"/></Bounds></WeatherObject></Weather>'):
        sky.write_text(content)
        os.utime(sky, ns=(10**18, 10**18))
        assert said() == "", content
    sky.write_text(f"<Weather>{_cell()}</Weather>")
    os.utime(sky, ns=(10**18, 10**18))
    second = tmp_path / "WOFF" / "Copy" / "weather" / "Flight.xml"
    second.parent.mkdir(parents=True)
    second.write_text("<Weather/>")
    assert said() == ""


def test_the_plan_is_kept_by_flight_and_its_weather_is_not_forgotten(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    assert _record(db, _file(), "Sleet")
    with closing(sqlite3.connect(path)) as other:  # A known flight needs no write.
        other.execute("BEGIN IMMEDIATE")
        assert _record(db, _file())
        other.rollback()
    assert _query(path, "SELECT * FROM mission_plans") == [
        ("1916-09-21", "09:05", "Scout A", "Sample Squadron", ORDERS, "Sleet")]
    stored = "SELECT kind, altitude, minutes, latitude, longitude FROM mission_route_points ORDER BY position"
    assert [RoutePoint(*row) for row in _query(path, stored)] == list(POINTS)
    assert _record(db, _file(route="").replace(b"Hold", b"Leave"))
    # Another plan at the same moment is another flight, so the old weather is not its own.
    assert _query(path, "SELECT orders, weather FROM mission_plans") == [
        ("Fictional orders. Leave the line.", None)]
    assert _query(path, stored) == []
    assert not _record(db, _file().replace(b' Time="9:05"', b""))
    assert _query(path, "SELECT (SELECT COUNT(*) FROM pilots) + (SELECT COUNT(*) FROM missions)") == [(0,)]
    db.close()


@pytest.mark.parametrize("height", ["1e300", "1e19", "nan", "-inf", "low"])
def test_a_damaged_height_does_not_cost_the_flight(tmp_path: Path, height: str) -> None:
    path = tmp_path / "careers.db"
    db = DatabaseManager(str(path))
    unit = b'<Unit Type="Scout B" PilotFirstName="Fictional" PilotLastName="Birch"/></AirFormation>'
    assert _record(db, _file(f'<Waypoint Type="Turn" Alt="{height}"/>').replace(b"</AirFormation>", unit))
    assert _query(path, "SELECT kind, altitude FROM mission_route_points") == [("Turn", None)]
    assert _query(path, "SELECT name FROM mission_companions") == [("Fictional Birch",)]
    db.close()


def test_the_watchdog_reads_the_plan_and_the_weather_of_the_last_flight(tmp_path: Path) -> None:
    mission, _ = _game(tmp_path, _cell(falling="HeavyRain"))
    config = WatchdogConfig(
        watch_paths=[str(mission.parent)], export_path=str(tmp_path / "export" / "careers.db"),
        stability_timeout_sec=2, stability_check_interval_sec=0.01)
    watchdog = WoFFWatchdog(config)
    try:
        assert watchdog.start()
        handler = watchdog._handler
        assert handler is not None and handler.wait_initial([str(mission)], 20)
        assert _query(Path(config.export_path), "SELECT orders, weather FROM mission_plans") == [(ORDERS, "Rain")]
    finally:
        watchdog._cleanup(suppress_errors=True)


def test_migration_from_39_adds_the_tables_and_keeps_the_companions(tmp_path: Path) -> None:
    path = tmp_path / "careers.db"
    DatabaseManager(str(path)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP TABLE mission_plans")
        connection.execute("DROP TABLE mission_route_points")
        connection.execute("INSERT INTO mission_companions VALUES "
                           "('1916-09-21', '09:05', 'Scout A', '', 0, 'Fictional Birch', NULL)")
        connection.execute("UPDATE meta SET value = '3.9' WHERE key = 'schema_version'")
    db = DatabaseManager(str(path))
    assert _record(db, _file())
    db.close()
    assert _query(path, "SELECT name FROM mission_companions") == [("Fictional Birch",)]
    assert _query(path, "SELECT value FROM meta WHERE key = 'schema_version'") == [(SCHEMA_VERSION,)]
    assert list((path.parent / ".woff-migration-backups").glob("*.backup.sqlite"))
