from django.conf import settings
from django.core.cache import cache

from .http import get_json


def search(query: str) -> list[dict]:
    key = "places:" + "".join(c if c.isalnum() else "_" for c in query.lower())
    if (cached := cache.get(key)) is not None:
        return cached
    # The coordinates nudge results toward the middle of the United States.
    status, body = get_json(
        "address search", f"{settings.PHOTON_URL}/api/", {"q": query, "limit": 8, "lang": "en", "lat": 39, "lon": -98}, 10
    )
    places, seen = [], set()
    for feature in body.get("features", []) if status == 200 else []:
        info = feature["properties"]
        if info.get("type") == "county" or info.get("osm_value") == "county":
            continue
        street = " ".join(filter(None, [info.get("housenumber"), info.get("street")]))
        parts = [info.get("name"), street, info.get("city"), info.get("state")]
        if info.get("countrycode") != "US":
            parts.append(info.get("country"))
        label = ", ".join(dict.fromkeys(filter(None, parts)))
        if label and label not in seen:
            seen.add(label)
            lon, lat = feature["geometry"]["coordinates"]
            places.append({"label": label, "lat": lat, "lon": lon})
    cache.set(key, places[:5], 24 * 3600)
    return places[:5]
