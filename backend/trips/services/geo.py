"""Small geometry helpers. Points are (lat, lon) in degrees and distances are miles."""
import math

MILES_PER_DEGREE = 69.0
METERS_PER_MILE = 1609.344


def distance(a: tuple, b: tuple) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def decode_polyline(encoded: str, precision: int = 6) -> list[tuple]:
    points, index, lat, lon, factor = [], 0, 0, 0, 10**precision
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


def simplify(points: list[tuple], tolerance: float) -> list[int]:
    """Douglas-Peucker. Returns the indexes to keep, so parallel arrays stay in step."""
    if len(points) < 3:
        return list(range(len(points)))
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        (ay, ax), (by, bx) = points[start], points[end]
        dy, dx = by - ay, bx - ax
        length_sq = dx * dx + dy * dy
        worst, worst_index = 0.0, None
        for i in range(start + 1, end):
            py, px = points[i][0] - ay, points[i][1] - ax
            t = max(0.0, min(1.0, (px * dx + py * dy) / length_sq)) if length_sq else 0.0
            offset = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if offset > worst:
                worst, worst_index = offset, i
        if worst_index is not None and worst > tolerance * tolerance:
            keep.add(worst_index)
            stack += [(start, worst_index), (worst_index, end)]
    return sorted(keep)


def detour_point(origin: tuple, destination: tuple, side: float) -> tuple:
    """A point beside the middle of the trip. `side` is a signed share of the trip's length."""
    lat = (origin[0] + destination[0]) / 2
    lon = (origin[1] + destination[1]) / 2
    shrink = math.cos(math.radians(lat))
    dy = destination[0] - origin[0]
    dx = (destination[1] - origin[1]) * shrink
    return lat + dx * side, lon - dy * side / shrink
