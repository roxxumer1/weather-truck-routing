"""Puts the pieces together: routes, then weather at each checkpoint's arrival time, then the choice."""
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import recommend, risk, weather
from .geo import MILES_PER_DEGREE, distance
from .http import PlanError
from .routing import Route, find_routes

MAX_DEPARTURE_DAYS = 10
MAX_CHECKPOINT_PLACES = 300
MAX_CORRIDOR_PLACES = 180
CORRIDOR_MILES = 30
HEATMAP_HOURS = 48


def checkpoint_miles(total: float, interval: int) -> list[float]:
    """Every `interval` miles from the origin, and always the destination."""
    miles = [float(m) for m in range(0, math.ceil(total), interval)]
    return miles + [total]


def local_departure(origin: tuple, wall_clock: datetime) -> datetime:
    """Read the entered time in the origin's own time zone, wherever the browser is."""
    now = datetime.now(timezone.utc)
    zone = weather.forecasts([origin], now, now, 1)[0].timezone
    departure = wall_clock.replace(tzinfo=ZoneInfo(zone))
    if departure < now - timedelta(hours=1):
        raise PlanError("The departure time is in the past.")
    if departure > now + timedelta(days=MAX_DEPARTURE_DAYS):
        raise PlanError(f"Forecasts are only useful up to {MAX_DEPARTURE_DAYS} days ahead. Pick an earlier departure.")
    return departure


def corridor(routes: list[Route]) -> dict:
    """A regular grid of points around all the routes, for the heatmap."""
    samples = []
    for route in routes:
        steps = max(2, int(route.distance_miles / 5))
        samples += [route.at_mile(route.distance_miles * i / steps)[0] for i in range(steps + 1)]
    shrink = math.cos(math.radians(sum(lat for lat, _ in samples) / len(samples)))
    spacing = 0.15
    while True:
        width = max(CORRIDOR_MILES, 0.75 * spacing * MILES_PER_DEGREE)
        reach = width + 0.5 * spacing * MILES_PER_DEGREE
        steps = math.ceil(reach / (spacing * MILES_PER_DEGREE))
        nodes = set()
        for lat, lon in samples:
            if len(nodes) > MAX_CORRIDOR_PLACES:
                break
            y, x = round(lat / spacing), round(lon * shrink / spacing)
            for i in range(-steps, steps + 1):
                for j in range(-steps, steps + 1):
                    node = (y + i, x + j)
                    if node not in nodes:
                        point = (node[0] * spacing, node[1] * spacing / shrink)
                        if distance(point, (lat, lon)) <= reach:
                            nodes.add(node)
        if len(nodes) <= MAX_CORRIDOR_PLACES:
            break
        spacing *= 1.2
    return {
        "points": [[round(y * spacing, 3), round(x * spacing / shrink, 3)] for y, x in sorted(nodes)],
        "spacing_miles": round(spacing * MILES_PER_DEGREE, 1),
        "width_miles": round(width, 1),
    }


def plan_trip(origin: dict, destination: dict, wall_clock: datetime, load_lb: float, interval: int) -> dict:
    start, end = (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])
    departure = local_departure(start, wall_clock)
    routes = find_routes(start, end)

    arrival = departure + timedelta(minutes=max(route.duration_minutes for route in routes))
    stops = []  # (route index, mile, point, minutes)
    for i, route in enumerate(routes):
        for mile in checkpoint_miles(route.distance_miles, interval):
            point, minutes = route.at_mile(mile)
            stops.append((i, mile, point, minutes))
    forecasts = weather.forecasts([stop[2] for stop in stops], departure, arrival, MAX_CHECKPOINT_PLACES)

    checkpoints = [[] for _ in routes]
    for (i, mile, (lat, lon), minutes), forecast in zip(stops, forecasts):
        eta = departure + timedelta(minutes=minutes)
        conditions = forecast.at(eta)
        found = risk.assess(conditions, load_lb)
        checkpoints[i].append(
            {
                "mile": round(mile, 1),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "minutes": round(minutes, 1),
                "eta": eta.astimezone(ZoneInfo(forecast.timezone)).isoformat(timespec="minutes"),
                "zone": eta.astimezone(ZoneInfo(forecast.timezone)).strftime("%Z"),
                "level": int(found.level),
                "cause": found.cause,
                "load_raised": found.load_raised,
                "wind_mph": round(conditions.wind_mph, 1),
                "gust_mph": round(conditions.gust_mph, 1),
                "rain_in": round(conditions.rain_in, 2),
                "snow_in": round(conditions.snow_in, 2),
            }
        )

    scores = [
        recommend.score([(c["mile"], c["level"]) for c in checkpoints[i]], route.distance_miles, route.duration_minutes)
        for i, route in enumerate(routes)
    ]
    best, reason = recommend.recommend(scores)
    return {
        "departure": departure.isoformat(timespec="minutes"),
        "departure_utc": departure.astimezone(timezone.utc).isoformat(timespec="minutes"),
        "load_lb": load_lb,
        "interval_miles": interval,
        "recommended": best,
        "reason": reason,
        "routes": [
            {
                "id": i,
                "roads": route.roads,
                "distance_miles": round(route.distance_miles, 1),
                "duration_minutes": round(route.duration_minutes),
                "worst_level": max(c["level"] for c in checkpoints[i]),
                "average_risk": round(scores[i].average_risk, 2),
                "miles_by_level": [round(scores[i].miles_by_level[level], 1) for level in risk.Level],
                "checkpoints": checkpoints[i],
                # [lon, lat, mile, minutes]
                "track": [
                    [round(lon, 5), round(lat, 5), round(mile, 2), round(minutes, 1)]
                    for (lat, lon), mile, minutes in zip(route.points, route.miles, route.minutes)
                ],
            }
            for i, route in enumerate(routes)
        ],
        "corridor": corridor(routes),
    }


def heatmap(points: list, departure: datetime, load_lb: float) -> dict:
    """Risk index at each corridor point for every hour from departure to 48 hours later."""
    hours = [departure + timedelta(hours=h) for h in range(HEATMAP_HOURS + 1)]
    forecasts = weather.forecasts([tuple(p) for p in points], hours[0], hours[-1], MAX_CORRIDOR_PLACES)
    return {"values": [[round(risk.risk_index(f.at(hour), load_lb), 2) for f in forecasts] for hour in hours]}
