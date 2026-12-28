"""One place for upstream calls, so every failure becomes a message the driver can act on."""
import requests

_session = requests.Session()
_session.headers["User-Agent"] = "weather-truck-routing/1.0"


class UpstreamError(Exception):
    """An outside service failed. The message is safe to show to the user."""


class PlanError(Exception):
    """The request is valid but cannot be planned. The message is safe to show to the user."""


def get_json(service: str, url: str, params: dict | None = None, timeout: int = 25) -> tuple[int, dict | list]:
    try:
        response = _session.get(url, params=params, timeout=timeout)
        body = response.json()
    except (requests.RequestException, ValueError) as error:
        raise UpstreamError(f"The {service} service did not answer. Try again in a moment.") from error
    if response.status_code == 429:
        raise UpstreamError(f"The free {service} service is at its limit. Wait a minute and try again.")
    if response.status_code >= 500:
        raise UpstreamError(f"The {service} service is having trouble. Try again in a moment.")
    return response.status_code, body
