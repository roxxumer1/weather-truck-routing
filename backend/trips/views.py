from functools import wraps

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import HeatmapSerializer, PlanSerializer
from .services import geocoding, planner
from .services.http import PlanError, UpstreamError


def explain_errors(view):
    @wraps(view)
    def wrapped(request):
        try:
            return view(request)
        except PlanError as error:
            return Response({"detail": str(error)}, status=422)
        except UpstreamError as error:
            return Response({"detail": str(error)}, status=502)

    return wrapped


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["GET"])
@explain_errors
def places(request):
    query = request.query_params.get("q", "").strip()
    return Response(geocoding.search(query[:200]) if len(query) >= 3 else [])


@api_view(["POST"])
@explain_errors
def plan(request):
    form = PlanSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    return Response(
        planner.plan_trip(
            data["origin"], data["destination"], data["departure"], data["load_lb"], data["interval_miles"]
        )
    )


@api_view(["POST"])
@explain_errors
def heatmap(request):
    form = HeatmapSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    data = form.validated_data
    return Response(planner.heatmap(data["points"], data["departure_utc"], data["load_lb"]))
