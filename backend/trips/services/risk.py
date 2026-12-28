"""The risk and load rules from the brief, as pure functions.

Each condition has four thresholds that split it into five levels:
Low | Moderate | High | Severe | No Travel.

The brief's rain and snow ranges share their endpoints (0.10-0.25, 0.25-0.50). A value on a shared
endpoint takes the higher level. The last step for rain and snow is written as ">1.00" and ">3.0",
so exactly 1.00 and 3.0 stay Severe. Wind is ">=55", so exactly 55 is No Travel.
"""
from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in: float  # inches per hour
    snow_in: float  # inches per hour


@dataclass(frozen=True)
class Assessment:
    level: Level
    cause: str  # the condition that set the level: "wind", "rain" or "snow"
    load_raised: bool  # True when the load rules pushed wind above its table level


WIND = (25, 35, 45, 55)
RAIN = (0.10, 0.25, 0.50, 1.00)
SNOW = (0.5, 1.0, 2.0, 3.0)


def wind_thresholds(load_lb: float) -> tuple:
    """The load rules only ever move wind up, which is the same as lowering its thresholds.

    45-54 mph with more than 30,000 lb is No Travel, so No Travel starts at 45.
    35-44 mph with more than 40,000 lb is Severe, so Severe starts at 35 and High disappears.
    """
    moderate, high, severe, no_travel = WIND
    if load_lb > 30_000:
        no_travel = severe
    if load_lb > 40_000:
        severe = high
    return moderate, high, severe, no_travel


def _level(value: float, thresholds: tuple, last_is_exclusive: bool) -> Level:
    moderate, high, severe, no_travel = thresholds
    if value > no_travel or (value == no_travel and not last_is_exclusive):
        return Level.NO_TRAVEL
    if value >= severe:
        return Level.SEVERE
    if value >= high:
        return Level.HIGH
    if value >= moderate:
        return Level.MODERATE
    return Level.LOW


def assess(weather: Weather, load_lb: float) -> Assessment:
    """The worst of the three conditions sets the level."""
    table_wind = _level(weather.wind_mph, WIND, last_is_exclusive=False)
    levels = {
        "wind": _level(weather.wind_mph, wind_thresholds(load_lb), last_is_exclusive=False),
        "rain": _level(weather.rain_in, RAIN, last_is_exclusive=True),
        "snow": _level(weather.snow_in, SNOW, last_is_exclusive=True),
    }
    cause = max(levels, key=levels.get)
    return Assessment(levels[cause], cause, cause == "wind" and levels["wind"] > table_wind)


def _index(value: float, thresholds: tuple) -> float:
    lower = 0.0
    for level, upper in enumerate(thresholds):
        if value < upper:
            return level + (value - lower) / (upper - lower)
        lower = upper
    return min(5.0, 4 + (value - lower) / lower)


def risk_index(weather: Weather, load_lb: float) -> float:
    """A continuous 0-5 version of the level, for the heatmap. int(index) is the level."""
    return max(
        _index(weather.wind_mph, wind_thresholds(load_lb)),
        _index(weather.rain_in, RAIN),
        _index(weather.snow_in, SNOW),
    )
