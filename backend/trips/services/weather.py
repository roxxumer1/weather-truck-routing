"""Hourly forecasts from Open-Meteo, fetched in batches and shared between nearby points."""
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from .http import UpstreamError, get_json
from .risk import Weather

HOUR = 3600
BATCH = 100
FORECAST_DAYS = 15  # Open-Meteo gives 16 days, counting today
VARIABLES = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"


@dataclass
class Forecast:
    """Hourly values for one place. Times are Unix seconds."""

    timezone: str
    start: int
    wind: list
    gust: list
    rain: list
    snow: list

    def at(self, when: datetime) -> Weather:
        position = (when.timestamp() - self.start) / HOUR
        if not 0 <= position <= len(self.wind) - 1:
            raise UpstreamError("The forecast does not reach far enough for this trip.")
        before = min(int(position), len(self.wind) - 2)
        share = position - before

        def interpolate(series):
            return series[before] + (series[before + 1] - series[before]) * share

        # Wind is a value at the hour. Rain and snow are totals for the hour that ends at the timestamp,
        # so the hour containing `when` is stored under the next full hour.
        ending = math.ceil(position)
        return Weather(interpolate(self.wind), interpolate(self.gust), self.rain[ending], self.snow[ending])


def last_forecast_day() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=FORECAST_DAYS)


def _fetch(cells: list, first_day: str, last_day: str) -> dict:
    status, body = get_json(
        "weather",
        f"{settings.OPEN_METEO_URL}/v1/forecast",
        {
            "latitude": ",".join(f"{lat:.2f}" for lat, _ in cells),
            "longitude": ",".join(f"{lon:.2f}" for _, lon in cells),
            "hourly": VARIABLES,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "auto",
            "timeformat": "unixtime",
            "start_date": first_day,
            "end_date": last_day,
        },
    )
    if status != 200:
        raise UpstreamError("The weather service could not give a forecast for this trip.")
    places = body if isinstance(body, list) else [body]
    found = {}
    for cell, place in zip(cells, places, strict=True):
        hourly = place["hourly"]
        series = [hourly[name] for name in VARIABLES.split(",")]
        if any(value is None for values in series for value in values):
            raise UpstreamError("The weather forecast has a gap on this route. Try another departure time.")
        wind, gust, rain, showers, snow = series
        found[cell] = Forecast(
            place["timezone"], hourly["time"][0], wind, gust, [a + b for a, b in zip(rain, showers)], snow
        )
    return found


def forecasts(points: list, start: datetime, end: datetime, max_places: int) -> list[Forecast]:
    """One forecast per point.

    Points are snapped to a grid of about 7 miles, close to the resolution of the forecast itself.
    If a long trip still needs more than `max_places`, the grid gets coarser until it fits.
    """
    size = 0.1
    while True:
        snapped = [(round(round(lat / size) * size, 2), round(round(lon / size) * size, 2)) for lat, lon in points]
        if len(set(snapped)) <= max_places:
            break
        size *= 1.25

    # Dates are read in each place's own time zone, so ask for a day either side.
    first_day = (start - timedelta(days=1)).date().isoformat()
    last_day = min(end + timedelta(days=1), last_forecast_day()).date().isoformat()

    def key(cell):
        return f"weather:{cell[0]},{cell[1]}:{first_day}:{last_day}"

    cells = sorted(set(snapped))
    found = {cell: hit for cell in cells if (hit := cache.get(key(cell)))}
    missing = [cell for cell in cells if cell not in found]
    batches = [missing[i : i + BATCH] for i in range(0, len(missing), BATCH)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(lambda cells: _fetch(cells, first_day, last_day), batches):
            found.update(batch)
            cache.set_many({key(cell): forecast for cell, forecast in batch.items()}, 1800)
    return [found[cell] for cell in snapped]
