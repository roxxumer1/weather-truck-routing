"""Three distinct driving routes from OSRM.

OSRM often returns only one or two alternatives. To reach three, we also ask for routes through a point
beside the middle of the trip, on each side, and keep those that differ enough and are not much slower.
"""
import bisect
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property

from django.conf import settings
from django.core.cache import cache

from .geo import METERS_PER_MILE, decode_polyline, detour_point, distance, simplify
from .http import PlanError, get_json

ROUTE_COUNT = 3
DETOUR_SIDES = (0.12, -0.12, 0.25, -0.25, 0.4, -0.4)
# (slowest allowed against the fastest route, largest allowed overlap). Relaxed only when needed.
LIMITS = ((1.35, 0.75), (1.7, 0.9))
CELL = 0.03  # degrees, about 2 miles
SECONDS_BETWEEN_CALLS = 1.0  # the public OSRM server's usage policy


@dataclass(eq=False)
class Route:
    points: list  # (lat, lon)
    miles: list  # distance from the origin at each point
    minutes: list  # driving time from the origin at each point
    roads: list = field(default_factory=list)  # main road names, longest first

    @property
    def distance_miles(self) -> float:
        return self.miles[-1]

    @property
    def duration_minutes(self) -> float:
        return self.minutes[-1]

    def at_mile(self, mile: float) -> tuple:
        """((lat, lon), minutes) at a distance along the route."""
        i = min(max(bisect.bisect_left(self.miles, mile), 1), len(self.miles) - 1)
        span = self.miles[i] - self.miles[i - 1]
        t = min(1.0, max(0.0, (mile - self.miles[i - 1]) / span)) if span else 0.0

        def mix(a, b):
            return a + (b - a) * t

        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        return (mix(lat1, lat2), mix(lon1, lon2)), mix(self.minutes[i - 1], self.minutes[i])

    @cached_property
    def cells(self) -> dict:
        """Miles driven in each grid cell, used to compare two routes."""
        found = Counter()
        mile = 0.0
        while mile <= self.distance_miles:
            (lat, lon), _ = self.at_mile(mile)
            found[(round(lat / CELL), round(lon / CELL))] += 1
            mile += 1.0
        return found


def overlap(a: Route, b: Route) -> float:
    """Share of route `a` that also belongs to route `b`."""
    ours, theirs = a.cells, b.cells
    shared = sum(
        n for (y, x), n in ours.items() if any((y + i, x + j) in theirs for i in (-1, 0, 1) for j in (-1, 0, 1))
    )
    return shared / max(1, sum(ours.values()))


def _trim_spur(points: list, joins: list) -> tuple[int, int] | None:
    """Range of points that only drive out to a detour point and back along the same road."""
    for join in joins:
        step = 0
        while 0 <= join - step - 1 and join + step + 1 < len(points) and points[join - step - 1] == points[join + step + 1]:
            step += 1
        if step:
            return join - step, join + step
    return None


def parse_route(raw: dict) -> Route:
    points = decode_polyline(raw["geometry"])
    lengths, durations, joins, roads = [], [], [], Counter()
    for leg in raw["legs"]:
        lengths += leg["annotation"]["distance"]
        durations += leg["annotation"]["duration"]
        joins.append(len(lengths))
        for step in leg.get("steps", []):
            # "I 80 Express; I 90" and "I 80" are the same road to a driver.
            if name := re.match(r"[A-Z]+[ -]?\d+", step.get("ref") or ""):
                roads[name.group()] += step["distance"]
    if len(points) != len(lengths) + 1:
        # The shape and the timings do not line up, so spread the time evenly over distance.
        lengths = [distance(a, b) * METERS_PER_MILE for a, b in zip(points, points[1:])]
        total = sum(lengths) or 1
        durations = [raw["duration"] * length / total for length in lengths]
        joins = []

    spur = _trim_spur(points, joins[:-1])
    if spur:
        start, end = spur
        points = points[: start + 1] + points[end + 1 :]
        lengths = lengths[:start] + lengths[end:]
        durations = durations[:start] + durations[end:]

    # Annotations leave out turn delays, so scale them to the total OSRM reports.
    scale = raw["duration"] / (sum(durations) or 1) if not spur else 1
    miles, minutes = [0.0], [0.0]
    for length, seconds in zip(lengths, durations):
        miles.append(miles[-1] + length / METERS_PER_MILE)
        minutes.append(minutes[-1] + seconds * scale / 60)
    return _thin(Route(points, miles, minutes, [name for name, _ in roads.most_common(3)]))


def _thin(route: Route) -> Route:
    """Drop points the map cannot show. Distances and times were already summed at full detail."""
    spacing = max(0.03, route.distance_miles / 4000)
    kept = [0]
    for i, mile in enumerate(route.miles):
        if mile - route.miles[kept[-1]] >= spacing:
            kept.append(i)
    if kept[-1] != len(route.miles) - 1:
        kept.append(len(route.miles) - 1)
    tolerance = max(0.0002, route.distance_miles * 1e-6)
    kept = [kept[i] for i in simplify([route.points[i] for i in kept], tolerance)]
    return Route(
        [route.points[i] for i in kept], [route.miles[i] for i in kept], [route.minutes[i] for i in kept], route.roads
    )


def _request(stops: list, alternatives: int | None = None) -> list[Route]:
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in stops)
    params = {"overview": "full", "geometries": "polyline6", "annotations": "duration,distance", "steps": "true"}
    if alternatives:
        params["alternatives"] = alternatives
    else:
        params["continue_straight"] = "false"  # allow a clean turn at the detour point, which we then trim
    status, body = get_json("routing", f"{settings.OSRM_URL}/route/v1/driving/{path}", params)
    if status != 200 or body.get("code") != "Ok":
        return []
    return [parse_route(raw) for raw in body["routes"]]


def _pick(candidates: list[Route]) -> list[Route]:
    """The fastest route, then the fastest ones that are clearly different from those already picked."""
    candidates = sorted(candidates, key=lambda route: route.duration_minutes)
    picked = candidates[:1]
    for slowest, most_overlap in LIMITS:
        for route in candidates:
            if len(picked) == ROUTE_COUNT:
                return picked
            if route in picked or route.duration_minutes > slowest * picked[0].duration_minutes:
                continue
            if all(overlap(route, other) <= most_overlap for other in picked):
                picked.append(route)
    return picked


def _enough(candidates: list[Route]) -> bool:
    fastest = min(route.duration_minutes for route in candidates)
    strict = [route for route in candidates if route.duration_minutes <= LIMITS[0][0] * fastest]
    picked = []
    for route in sorted(strict, key=lambda route: route.duration_minutes):
        if all(overlap(route, other) <= LIMITS[0][1] for other in picked):
            picked.append(route)
    return len(picked) >= ROUTE_COUNT


def find_routes(origin: tuple, destination: tuple) -> list[Route]:
    key = "routes:%.4f,%.4f:%.4f,%.4f" % (*origin, *destination)
    if cached := cache.get(key):
        return cached
    if distance(origin, destination) < 1:
        raise PlanError("The origin and destination are the same place.")

    candidates = _request([origin, destination], alternatives=ROUTE_COUNT)
    if not candidates:
        raise PlanError("No driving route connects these two places.")
    for side in DETOUR_SIDES:
        if _enough(candidates):
            break
        time.sleep(SECONDS_BETWEEN_CALLS)
        candidates += _request([origin, detour_point(origin, destination, side), destination])

    routes = _pick(candidates)
    cache.set(key, routes, 6 * 3600)
    return routes
