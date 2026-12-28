"""Scoring a route and choosing between routes, in the order the brief gives."""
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

    @property
    def rank(self) -> tuple:
        """Lower is better. Miles are compared as whole miles.

        Average risk is compared to one decimal. A detour over safe road lowers the average without avoiding
        any bad weather, so a tiny difference must not outweigh hours of extra driving.
        """
        return (
            round(self.miles_by_level[Level.SEVERE]),
            round(self.miles_by_level[Level.HIGH]),
            round(self.average_risk, 1),
            round(self.minutes),
        )


CRITERIA = (
    ("fewest Severe miles", lambda v: f"{v} mi"),
    ("fewest High miles", lambda v: f"{v} mi"),
    ("lowest average risk", lambda v: f"{v:.1f}"),
    ("shortest travel time", lambda v: f"{v // 60} h {v % 60:02d} min"),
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


def _drawback(fastest: Score, best: Score) -> str:
    """The first rule on which the fastest route loses to the recommended one."""
    if fastest.blocked:
        return "crosses a No Travel stretch"
    for label, theirs, ours in zip(("Severe miles", "High miles", "average risk"), fastest.rank, best.rank):
        if theirs != ours:
            return f"has more {label} ({theirs} against {ours})".replace("more average", "a higher average")
    return "scores the same on risk"


def recommend(scores: list[Score]) -> tuple[int | None, str]:
    """(index of the best route, why). The index is None when every route has a No Travel stretch."""
    open_routes = [i for i, s in enumerate(scores) if not s.blocked]
    if not open_routes:
        return None, "Every route crosses a No Travel stretch at this departure time. Delay the trip."
    best = min(open_routes, key=lambda i: scores[i].rank)
    fastest = min(range(len(scores)), key=lambda i: scores[i].minutes)
    saved = round(scores[best].minutes - scores[fastest].minutes)
    if saved > 0:
        return best, f"The fastest route saves {saved} min but {_drawback(scores[fastest], scores[best])}."
    others = [i for i in open_routes if i != best]
    if not others:
        if len(scores) == 1:
            return best, "It is the only route between these places."
        return best, "It is the only route without a No Travel stretch."
    runner_up = min(others, key=lambda i: scores[i].rank)
    for (name, show), ours, theirs in zip(CRITERIA, scores[best].rank, scores[runner_up].rank):
        if ours != theirs:
            return best, f"It has the {name}: {show(ours)}, against {show(theirs)} on the next best route."
    return best, "It ties with the next best route on risk and time."
