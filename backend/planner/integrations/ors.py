"""OpenRouteService directions: the only code that talks to the routing API."""
import logging
import time

import requests
from django.conf import settings

log = logging.getLogger(__name__)


class RoutingError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.message, self.status = message, status


def fetch_route(coordinates):
    """Truck route through the given [lng, lat] points (origin, optional via-points, destination).

    Returns {'coordinates', 'miles', 'seconds', 'knots'}. `knots` are (point_index, seconds from the start) at
    the end of every routing step: the route's own travel-time data, used later to work out ETAs.
    """
    if not settings.ORS_API_KEY:
        raise RoutingError('ORS_API_KEY is not set. Add your free OpenRouteService key to backend/.env.', 503)
    started = time.perf_counter()
    try:
        r = requests.post(
            f'{settings.ORS_BASE_URL}/{settings.ORS_PROFILE}/geojson',
            headers={'Authorization': settings.ORS_API_KEY, 'Content-Type': 'application/json'},
            json={'coordinates': coordinates, 'instructions': True, 'geometry_simplify': True,
                  'radiuses': [-1] * len(coordinates)},     # -1: snap to the nearest road however far it is
            timeout=60)
    except requests.RequestException as exc:
        raise RoutingError(f'Routing service unreachable: {exc.__class__.__name__}', 502)
    log.info('ORS %s responded %s in %.2f s', settings.ORS_PROFILE, r.status_code, time.perf_counter() - started)

    if r.status_code in (401, 403):
        raise RoutingError('The routing API key was rejected. Check ORS_API_KEY.', 503)
    if r.status_code == 429:
        raise RoutingError('Routing rate limit reached (free tier). Try again in a minute.', 503)
    if r.status_code >= 500:
        raise RoutingError('The routing service is having problems. Try again shortly.', 502)
    if r.status_code != 200:
        raise RoutingError('No drivable truck route was found between those places.', 422)

    feature = r.json()['features'][0]
    summary = feature['properties']['summary']
    knots, elapsed = [(0, 0.0)], 0.0
    for segment in feature['properties']['segments']:
        for step in segment['steps']:
            elapsed += step['duration']
            knots.append((step['way_points'][1], elapsed))
    return {'coordinates': feature['geometry']['coordinates'], 'miles': summary['distance'] / 1609.344,
            'seconds': summary['duration'], 'knots': knots}
