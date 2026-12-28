from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import SimpleTestCase

from trips.services import routing
from trips.services.http import UpstreamError
from trips.services.weather import Forecast

from .fakes import FakeUpstream, osrm

CHICAGO = {"label": "Chicago, Illinois", "lat": 41.8781, "lon": -87.6298}
DENVER = {"label": "Denver, Colorado", "lat": 39.7392, "lon": -104.9903}


def tomorrow():
    return (datetime.now(ZoneInfo("America/Chicago")) + timedelta(days=1)).strftime("%Y-%m-%dT08:00")


class ApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.upstream = FakeUpstream()
        for module in ("routing", "weather", "geocoding"):
            patcher = patch(f"trips.services.{module}.get_json", lambda *a, **k: self.upstream(*a, **k))
            patcher.start()
            self.addCleanup(patcher.stop)
        sleep = patch("trips.services.routing.time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def plan(self, **changes):
        body = {"origin": CHICAGO, "destination": DENVER, "departure": tomorrow(), "load_lb": 20_000, "interval_miles": 25}
        return self.client.post("/api/plan", {**body, **changes}, content_type="application/json")

    def test_returns_three_different_routes(self):
        body = self.plan().json()
        self.assertEqual(len(body["routes"]), 3)
        self.assertEqual(len({r["distance_miles"] for r in body["routes"]}), 3)

    def test_checkpoints_follow_the_interval_and_end_at_the_destination(self):
        for interval in (10, 25, 50):
            route = self.plan(interval_miles=interval).json()["routes"][0]
            miles = [c["mile"] for c in route["checkpoints"]]
            self.assertEqual(miles[:3], [0, interval, 2 * interval])
            self.assertEqual(miles[-1], route["distance_miles"])
            self.assertLessEqual(miles[-1] - miles[-2], interval)

    def test_departure_is_the_origins_local_time_and_etas_use_local_zones(self):
        body = self.plan().json()
        self.assertTrue(body["departure"].startswith(tomorrow()))
        first, last = body["routes"][0]["checkpoints"][0], body["routes"][0]["checkpoints"][-1]
        self.assertEqual(first["eta"], body["departure"])
        self.assertIn(last["zone"], ("MST", "MDT"))
        drive = datetime.fromisoformat(last["eta"]) - datetime.fromisoformat(first["eta"])
        self.assertAlmostEqual(drive.total_seconds() / 60, body["routes"][0]["duration_minutes"], delta=1.5)

    def test_weather_is_read_at_the_arrival_time(self):
        """A storm covers the whole map, but only from 6 hours after departure."""
        depart = datetime.fromisoformat(tomorrow()).replace(tzinfo=ZoneInfo("America/Chicago")).timestamp()
        self.upstream.conditions = lambda lat, lon, t: (48 if t >= depart + 6 * 3600 else 5, 50, 0, 0, 0)
        for stop in self.plan().json()["routes"][0]["checkpoints"]:
            if stop["minutes"] <= 300:
                self.assertEqual(stop["level"], 0)
            if stop["minutes"] >= 360:
                self.assertEqual(stop["level"], 3)

    def test_recommends_the_route_that_avoids_the_storm(self):
        self.upstream.conditions = lambda lat, lon, t: (5, 5, 0, 0, 2.5 if 40 < lat < 41.6 and -99 < lon < -93 else 0)
        body = self.plan().json()
        best = body["routes"][body["recommended"]]
        self.assertEqual(best["miles_by_level"][3], min(r["miles_by_level"][3] for r in body["routes"]))
        self.assertNotEqual(body["recommended"], 0)
        self.assertIn("Severe", body["reason"])

    def test_recommends_nothing_when_every_route_is_blocked(self):
        self.upstream.conditions = lambda lat, lon, t: (60, 70, 0, 0, 0)
        self.assertIsNone(self.plan().json()["recommended"])

    def test_heavier_load_changes_the_answer(self):
        self.upstream.conditions = lambda lat, lon, t: (48, 55, 0, 0, 0)
        self.assertEqual(self.plan(load_lb=20_000).json()["routes"][0]["worst_level"], 3)
        self.assertEqual(self.plan(load_lb=35_000).json()["routes"][0]["worst_level"], 4)

    def test_heatmap_covers_0_to_48_hours(self):
        body = self.plan().json()
        points = body["corridor"]["points"]
        self.assertLessEqual(len(points), 180)
        answer = self.client.post(
            "/api/heatmap",
            {"points": points, "departure_utc": body["departure_utc"], "load_lb": 20_000},
            content_type="application/json",
        ).json()
        self.assertEqual((len(answer["values"]), len(answer["values"][0])), (49, len(points)))

    def test_long_trip_stays_inside_the_weather_limit(self):
        self.plan(origin={"label": "NYC", "lat": 40.7128, "lon": -74.006}, destination={"label": "LA", "lat": 34.0522, "lon": -118.2437}, interval_miles=10)
        places = sum(len(p["latitude"].split(",")) for service, p in self.upstream.calls if service == "weather")
        self.assertLessEqual(places, 301)

    def test_rejects_bad_input(self):
        self.assertEqual(self.plan(interval_miles=30).status_code, 400)
        self.assertEqual(self.plan(load_lb=-1).status_code, 400)
        self.assertEqual(self.plan(departure="soon").status_code, 400)
        self.assertEqual(self.plan(departure="2020-01-01T08:00").status_code, 422)
        self.assertEqual(self.plan(departure=(datetime.now() + timedelta(days=13)).strftime("%Y-%m-%dT08:00")).status_code, 422)
        self.assertEqual(self.plan(destination=CHICAGO).status_code, 422)

    def test_upstream_failure_is_explained(self):
        def down(*args, **kwargs):
            raise UpstreamError("The weather service did not answer. Try again in a moment.")

        self.upstream = down
        answer = self.plan()
        self.assertEqual(answer.status_code, 502)
        self.assertIn("weather service", answer.json()["detail"])

    def test_place_search(self):
        self.assertEqual(self.client.get("/api/places?q=dallas").json()[0]["label"], "Dallas, Texas")
        self.assertEqual(self.client.get("/api/places?q=da").json(), [])


class RouteTests(SimpleTestCase):
    def test_detour_spur_is_trimmed(self):
        a, b, via = (40.0, -90.0), (40.0, -95.0), (41.0, -92.5)
        raw = osrm([a, via, b])["routes"][0]
        route = routing.parse_route(raw)
        spur_miles = 2 * 10 * 0.002 * 69
        self.assertAlmostEqual(route.distance_miles, raw["distance"] / 1609.344 - spur_miles, delta=0.3)
        self.assertEqual(route.miles, sorted(route.miles))
        self.assertEqual(route.minutes, sorted(route.minutes))


class ForecastTests(SimpleTestCase):
    def test_rain_comes_from_the_hour_being_driven_and_wind_is_interpolated(self):
        forecast = Forecast("UTC", 0, [10, 20, 30], [0, 0, 0], [0.1, 0.2, 0.3], [0, 0, 0])
        found = forecast.at(datetime.fromtimestamp(1800, timezone.utc))
        self.assertEqual((found.wind_mph, found.rain_in), (15, 0.2))
        self.assertEqual(forecast.at(datetime.fromtimestamp(3600, timezone.utc)).rain_in, 0.2)
