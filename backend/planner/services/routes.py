"""Generate the three route options (direct + one detour on each side) using the routing API."""
import csv
import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.core.cache import cache

from planner.domain.alternatives import side_candidates
from planner.domain.geo import RouteGeometry, overlap_fraction
from planner.integrations.ors import RoutingError, fetch_route

log = logging.getLogger(__name__)
MAX_EXTRA_FACTOR = 1.6      # a detour may be at most 60% longer than the direct route
SAME_ROUTE_OVERLAP = 0.9    # two routes sharing 90% of their points count as the same route


@lru_cache(maxsize=1)
def _cities():
    with open(Path(__file__).resolve().parent.parent / 'data' / 'via_cities.csv', newline='') as f:
        return [{'name': r['name'], 'state': r['state'], 'lat': float(r['lat']), 'lng': float(r['lng'])}
                for r in csv.DictReader(f)]


def _geometry(route):
    return RouteGeometry(route['coordinates'], route['miles'], route['knots'])


def _is_new(candidate, others, direct_miles):
    """A detour is useful only if it is not absurdly long and not the same road as a route we already have."""
    if candidate['miles'] > direct_miles * MAX_EXTRA_FACTOR:
        return False
    a = _geometry(candidate).sample(5)
    return all(overlap_fraction(a, _geometry(o).sample(5)) < SAME_ROUTE_OVERLAP for o in others)


def _try_via(origin, destination, via):
    """The route through one via-point, or None if the routing API cannot do it."""
    try:
        route = fetch_route([[origin[1], origin[0]], [via['lng'], via['lat']], [destination[1], destination[0]]])
    except RoutingError as exc:
        log.info('Detour via %s failed: %s', via['label'], exc.message)
        return None
    return dict(route, via=via['label'])


def get_routes(origin, destination):
    """Up to 3 routes, fastest first, each with `via` (None for the direct one). Cached per origin/destination.

    The direct route and the first detour on each side are requested in parallel (3 calls). A second candidate
    via-point is tried, one extra call, only when the first detour is rejected.
    """
    key = 'routes:' + hashlib.md5(
        f'{origin[0]:.2f},{origin[1]:.2f}>{destination[0]:.2f},{destination[1]:.2f}'.encode()).hexdigest()
    cached = cache.get(key)
    if cached:
        return cached

    sides = side_candidates(origin, destination, _cities())
    with ThreadPoolExecutor(max_workers=3) as pool:
        direct_future = pool.submit(fetch_route, [[origin[1], origin[0]], [destination[1], destination[0]]])
        first = {side: pool.submit(_try_via, origin, destination, sides[side][0]) for side in sides}
        direct = dict(direct_future.result(), via=None)     # no direct route is a real error: let it raise
        first = {side: f.result() for side, f in first.items()}

    routes = [direct]
    for side in ('left', 'right'):
        for i, via in enumerate(sides[side]):
            route = first[side] if i == 0 else _try_via(origin, destination, via)
            if route and _is_new(route, routes, direct['miles']):
                routes.append(route)
                break
            if route:
                log.info('Detour via %s rejected (too long or the same road)', via['label'])
    routes.sort(key=lambda r: r['seconds'])
    cache.set(key, routes, settings.ROUTE_CACHE_SECONDS)
    return routes
