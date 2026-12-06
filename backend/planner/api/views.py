import logging

from django.core.cache import cache
from rest_framework.response import Response
from rest_framework.views import APIView

from planner.api.serializers import PlanInputSerializer
from planner.integrations.openmeteo import WeatherError
from planner.integrations.ors import RoutingError
from planner.integrations.photon import GeocodeError, search
from planner.services.plan_service import plan

log = logging.getLogger(__name__)


def _first_message(errors):
    """Flatten DRF's nested error dict to one readable sentence."""
    for field, value in errors.items():
        if isinstance(value, dict):
            return f'{field}: {_first_message(value)}'
        if isinstance(value, list) and value:
            return f'{field}: {value[0]}' if field != 'non_field_errors' else str(value[0])
    return 'Invalid request.'


def _error(message, status, **extra):
    return Response({'error': message, **extra}, status=status)


class PlanView(APIView):
    """POST: origin, destination, departure, load -> 3 routes, risk, recommendation and the heatmap data."""

    def post(self, request):
        s = PlanInputSerializer(data=request.data)
        if not s.is_valid():
            return _error(_first_message(s.errors), 400, fields=s.errors)
        d = s.validated_data
        o, de = d['origin'], d['destination']
        try:
            result = plan((o['lat'], o['lng'], o['label'] or f"{o['lat']:.3f}, {o['lng']:.3f}"),
                          (de['lat'], de['lng'], de['label'] or f"{de['lat']:.3f}, {de['lng']:.3f}"),
                          d['departure'], d['load_lb'], int(d['interval_miles']))
        except RoutingError as exc:
            return _error(exc.message, exc.status)
        except WeatherError as exc:
            return _error(str(exc), 502)
        response = Response(result)
        response['X-Response-Time-ms'] = str(result['meta']['elapsed_ms'])
        return response


class GeocodeView(APIView):
    """GET ?q=den -> up to 6 US places for the autocomplete."""

    def get(self, request):
        q = request.query_params.get('q', '').strip()
        if len(q) < 3:
            return Response({'results': []})
        key = f'geo:{q.lower()}'
        results = cache.get(key)
        if results is None:
            try:
                results = search(q)
            except GeocodeError as exc:
                return _error(str(exc), 502)
            cache.set(key, results, 3600)
        return Response({'results': results})


class HealthView(APIView):
    def get(self, request):
        return Response({'status': 'ok'})
