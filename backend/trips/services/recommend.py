"""Scoring a route and choosing between routes, in the order the brief gives."""
from collections.abc import Callable
from dataclasses import dataclass

from .risk import Level


@dataclass(frozen=True)
class Score:
    miles_by_level: dict  # Level -> miles
    average_risk: float  # 0 (Low) to 4 (No Travel), weighted by distance
    minutes: float

    @property
    def blocked(self) -> bool:
        return self.miles_by_level[Level.NO_TRAVEL] > 0


@dataclass(frozen=True)
class Rule:
    best: str
    worse: str
    value: Callable[[Score], float]
    show: Callable[[float], str]
    slack: float = 0  # routes this close to the best one count as equal


# A detour over safe road lowers the average without avoiding any bad weather. The slack on average risk
# stops such a detour from beating a route that is hours shorter and just as exposed.
RULES = (
    Rule("fewest Severe miles", "more Severe miles", lambda s: round(s.miles_by_level[Level.SEVERE]), lambda v: f"{v} mi"),
    Rule("fewest High miles", "more High miles", lambda s: round(s.miles_by_level[Level.HIGH]), lambda v: f"{v} mi"),
    Rule("lowest average risk", "a higher average risk", lambda s: s.average_risk, lambda v: f"{v:.2f}", slack=0.1),
    Rule("shortest travel time", "a longer travel time", lambda s: round(s.minutes), lambda v: f"{v // 60} h {v % 60:02d} min"),
)


def score(checkpoints: list, total_miles: float, minutes: float) -> Score:
    """`checkpoints` is a list of (mile, level). Each one speaks for the road halfway to its neighbours."""
    miles = {level: 0.0 for level in Level}
    for i, (mile, level) in enumerate(checkpoints):
        start = (checkpoints[i - 1][0] + mile) / 2 if i else 0.0
        end = (mile + checkpoints[i + 1][0]) / 2 if i + 1 < len(checkpoints) else total_miles
        miles[level] += end - start
    average = sum(level * m for level, m in miles.items()) / total_miles
    return Score(miles, average, minutes)


def recommend(scores: list[Score]) -> tuple[int | None, str]:
    """(index of the best route, why). The index is None when every route has a No Travel stretch.

    Each rule in turn removes the routes that lose on it, until one is left.
    """
    remaining = [i for i, s in enumerate(scores) if not s.blocked]
    if not remaining:
        return None, "Every route crosses a No Travel stretch at this departure time. Delay the trip."

    lost_on = {}  # route -> the rule that removed it, in order of removal
    for rule in RULES:
        lowest = min(rule.value(scores[i]) for i in remaining)
        losers = [i for i in remaining if rule.value(scores[i]) > lowest + rule.slack]
        losers.sort(key=lambda i: -rule.value(scores[i]))  # so the closest rival is removed last
        lost_on.update(dict.fromkeys(losers, rule))
        remaining = [i for i in remaining if i not in losers]
    best = remaining[0]

    fastest = min(range(len(scores)), key=lambda i: scores[i].minutes)
    saved = round(scores[best].minutes - scores[fastest].minutes)
    if saved > 0:
        if scores[fastest].blocked:
            return best, f"The fastest route saves {saved} min but crosses a No Travel stretch."
        rule = lost_on[fastest]
        ours, theirs = (rule.show(rule.value(scores[i])) for i in (best, fastest))
        return best, f"The fastest route saves {saved} min but has {rule.worse} ({theirs} against {ours})."
    if len(remaining) > 1:
        return best, "It ties with another route on risk and time."
    if not lost_on:
        return best, "It is the only route without a No Travel stretch." if len(scores) > 1 else "It is the only route."
    runner_up, rule = list(lost_on.items())[-1]
    ours, theirs = (rule.show(rule.value(scores[i])) for i in (best, runner_up))
    return best, f"It has the {rule.best}: {ours}, against {theirs} on the next best route."
