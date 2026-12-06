"""Choosing via-points for alternative routes: pure Python.

Free routing APIs only return alternative routes for short trips (OpenRouteService refuses them above
100 km), so for long trips we build the extra routes ourselves: route origin -> via-point -> destination,
where the via-point is a real city off to one side of the direct line. Highways between big cities are
what a driver would actually consider as a different way to go.
"""
import math

MILES_PER_DEG_LAT = 69.0
IDEAL_OFFSET = 0.12        # ideal sideways distance of the via-city, as a share of the trip length
SYNTHETIC_OFFSETS = (0.12, 0.25)   # with no city to use, sideways steps to try (share of the trip length)
MIN_OFFSET, MAX_OFFSET = 0.04, 0.30
ALONG_RANGE = (0.2, 0.8)   # the via-city must sit in the middle part of the trip


def _local_xy(lat, lng, lat0, lng0):
    """Flat-earth miles around the origin (fine for picking a side; routing does the real work)."""
    return ((lng - lng0) * math.cos(math.radians(lat0)) * MILES_PER_DEG_LAT, (lat - lat0) * MILES_PER_DEG_LAT)


def side_candidates(origin, destination, cities, per_side=2):
    """Best via-points for each side of the straight line origin -> destination.

    origin, destination: (lat, lng). cities: dicts with name, state, lat, lng.
    Returns {'left': [...], 'right': [...]} (closest to the ideal offset first). If a side has no suitable
    city, a synthetic point is used so we can still try to offer three routes.
    """
    lat0, lng0 = origin
    dx, dy = _local_xy(destination[0], destination[1], lat0, lng0)
    length = math.hypot(dx, dy)
    ux, uy = (dx / length, dy / length) if length else (1.0, 0.0)
    nx, ny = -uy, ux                                  # unit vector pointing to the left of the direction of travel

    found = {'left': [], 'right': []}
    for c in cities:
        x, y = _local_xy(c['lat'], c['lng'], lat0, lng0)
        along = (x * ux + y * uy) / length if length else 0
        side = x * nx + y * ny
        offset = abs(side) / length if length else 0
        if ALONG_RANGE[0] <= along <= ALONG_RANGE[1] and MIN_OFFSET <= offset <= MAX_OFFSET:
            found['left' if side > 0 else 'right'].append((abs(offset - IDEAL_OFFSET), c))

    result = {}
    for name, sign in (('left', 1), ('right', -1)):
        ranked = [dict(c, label=f"{c['name']}, {c['state']}") for _, c in sorted(found[name], key=lambda t: t[0])]
        if not ranked:    # no city: step sideways from the midpoint (the routing API snaps it to a road)
            ranked = []
            vx, vy = sign * nx, sign * ny       # which way this side points on the map (x east, y north)
            compass = ('east' if vx > 0 else 'west') if abs(vx) >= abs(vy) else ('north' if vy > 0 else 'south')
            for share in SYNTHETIC_OFFSETS:     # a second, wider step in case the first lands in water or on the same road
                mx, my = dx / 2 + sign * nx * length * share, dy / 2 + sign * ny * length * share
                lat = lat0 + my / MILES_PER_DEG_LAT
                lng = lng0 + mx / (MILES_PER_DEG_LAT * math.cos(math.radians(lat0)))
                ranked.append({'lat': lat, 'lng': lng, 'label': f'a detour to the {compass}'})
        result[name] = ranked[:per_side]
    return result
