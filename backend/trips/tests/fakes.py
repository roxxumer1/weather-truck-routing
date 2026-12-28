"""Stand-ins for OSRM, Open-Meteo and Photon, in the same response formats, so tests need no network."""
from datetime import datetime, timedelta, timezone


def encode_polyline(points, precision=6):
    out, last = [], (0, 0)
    for lat, lon in points:
        now = (round(lat * 10**precision), round(lon * 10**precision))
        for delta in (now[0] - last[0], now[1] - last[1]):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        last = now
    return "".join(out)


def _line(a, b, bend=0.0, n=200):
    points = []
    for i in range(n + 1):
        t = i / n
        push = bend * 4 * t * (1 - t)
        points.append((a[0] + (b[0] - a[0]) * t + (b[1] - a[1]) * push, a[1] + (b[1] - a[1]) * t - (b[0] - a[0]) * push))
    return points


def osrm(stops, speed_mph=57):
    """One bent line per leg pair. A middle stop is reached by a spur off the main road, as in real answers."""
    from trips.services.geo import METERS_PER_MILE, distance

    if len(stops) == 2:
        legs = [_line(*stops)]
    else:
        a, via, b = stops
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        bend = ((via[0] - middle[0]) * (b[1] - a[1]) - (via[1] - middle[1]) * (b[0] - a[0])) / (
            (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        )
        main = _line(a, b, bend)
        turn = main[100]
        spur = [(turn[0] + 0.002 * i, turn[1]) for i in range(1, 11)]
        legs = [main[:101] + spur, spur[::-1] + main[100:]]
    points, raw_legs, total_m, total_s = [], [], 0, 0
    for i, leg in enumerate(legs):
        lengths = [distance(p, q) * METERS_PER_MILE for p, q in zip(leg, leg[1:])]
        times = [m / METERS_PER_MILE / speed_mph * 3600 for m in lengths]
        points += leg if i == 0 else leg[1:]
        total_m, total_s = total_m + sum(lengths), total_s + sum(times)
        road = {0: "I 80", 1: "US 30"}[0 if len(stops) == 2 else 1]
        raw_legs.append({"annotation": {"distance": lengths, "duration": times}, "steps": [{"ref": road, "distance": sum(lengths)}]})
    route = {"geometry": encode_polyline(points), "legs": raw_legs, "distance": total_m, "duration": total_s}
    return {"code": "Ok", "routes": [route]}


def open_meteo(params, conditions):
    """`conditions(lat, lon, unix_seconds)` returns (wind, gust, rain, showers, snow)."""
    first = datetime.fromisoformat(params["start_date"]).replace(tzinfo=timezone.utc)
    last = datetime.fromisoformat(params["end_date"]).replace(tzinfo=timezone.utc) + timedelta(days=1)
    times = list(range(int(first.timestamp()), int(last.timestamp()), 3600))
    places = []
    for lat, lon in zip(map(float, params["latitude"].split(",")), map(float, params["longitude"].split(","))):
        rows = [conditions(lat, lon, t) for t in times]
        names = params["hourly"].split(",")
        places.append(
            {"timezone": "America/Chicago" if lon > -101 else "America/Denver", "hourly": {"time": times, **{n: [r[i] for r in rows] for i, n in enumerate(names)}}}
        )
    return places if len(places) > 1 else places[0]


class FakeUpstream:
    def __init__(self, conditions=lambda lat, lon, t: (10, 15, 0, 0, 0)):
        self.conditions, self.calls = conditions, []

    def __call__(self, service, url, params=None, timeout=0):
        self.calls.append((service, params))
        if service == "routing":
            stops = [tuple(map(float, reversed(p.split(",")))) for p in url.rsplit("/", 1)[1].split(";")]
            return 200, osrm(stops)
        if service == "weather":
            return 200, open_meteo(params, self.conditions)
        return 200, {"features": [{"properties": {"name": "Dallas", "state": "Texas", "countrycode": "US", "type": "city"}, "geometry": {"coordinates": [-96.797, 32.776]}}]}
