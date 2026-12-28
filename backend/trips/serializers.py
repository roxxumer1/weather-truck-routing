from datetime import datetime

from rest_framework import serializers

from .services.planner import MAX_CORRIDOR_PLACES


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class WallClockField(serializers.Field):
    """A local date and time with no zone, such as 2026-12-29T08:00."""

    def to_internal_value(self, data):
        try:
            value = datetime.fromisoformat(data)
        except (TypeError, ValueError):
            raise serializers.ValidationError("Enter a date and time.")
        if value.tzinfo:
            raise serializers.ValidationError("Send the origin's local time, without a time zone.")
        return value


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = WallClockField()
    load_lb = serializers.FloatField(min_value=0, max_value=80_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)


class HeatmapSerializer(serializers.Serializer):
    points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(min_value=-180, max_value=180), min_length=2, max_length=2),
        min_length=1,
        max_length=MAX_CORRIDOR_PLACES,
    )
    departure_utc = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=80_000)
