from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from planner.domain.geo import haversine_miles

US_LAT, US_LNG = (24.0, 50.0), (-125.0, -66.5)     # lower 48


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=US_LAT[0], max_value=US_LAT[1])
    lng = serializers.FloatField(min_value=US_LNG[0], max_value=US_LNG[1])
    label = serializers.CharField(required=False, allow_blank=True, max_length=200, default='')


class PlanInputSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=120_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50])

    def validate_departure(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=6):
            raise serializers.ValidationError('Departure is in the past.')
        if value > now + timedelta(days=15):
            raise serializers.ValidationError('Departure is beyond the 16-day weather forecast range.')
        return value

    def validate(self, data):
        o, d = data['origin'], data['destination']
        if haversine_miles(o['lat'], o['lng'], d['lat'], d['lng']) < 5:
            raise serializers.ValidationError('Origin and destination are the same place (or under 5 miles apart).')
        return data
