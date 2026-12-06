"""One plan request, end to end:

routes (routing API) -> checkpoints with ETAs -> ONE batched forecast for checkpoints + heatmap grid ->
risk per checkpoint -> miles by risk -> recommendation -> heatmap levels for hours 0..48 -> cache.
"""
import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from planner.domain.geo import RouteGeometry, checkpoint_miles, simplify_line
from planner.domain.grid import corridor_grid
from planner.domain.ranking import RouteScore, explain, rank
from planner.domain.risk import LEVEL_NAMES, assess, miles_by_level
from planner.services.routes import get_routes
from planner.services.weather import forecasts, reading_at, snap

log = logging.getLogger(__name__)
FORECAST_MAX_DAYS_AHEAD = 15      # Open-Meteo serves about 16 days


def _ms(since):
    return round((time.perf_counter() - since) * 1000, 1)


def plan(origin, destination, departure, load_lb, interval):
    """origin / destination: (lat, lng, label). departure: aware datetime. Returns the full API result dict."""
    started = time.perf_counter()
    key = 'plan:' + hashlib.md5(
        f'{origin[0]:.2f},{origin[1]:.2f}>{destination[0]:.2f},{destination[1]:.2f}|'
        f'{departure.astimezone(timezone.utc):%Y-%m-%dT%H:%M}|{load_lb}|{interval}'.encode()).hexdigest()
    hit = cache.get(key)
    if hit:
        return dict(hit, meta=dict(hit['meta'], cached=True, elapsed_ms=_ms(started)))

    timings = {}
    departure = departure.astimezone(timezone.utc)

    # 1. Routes
    t = time.perf_counter()
    raw_routes = get_routes(origin[:2], destination[:2])
    timings['routing_ms'] = _ms(t)

    # 2. Checkpoints and their ETAs (from the route's own step durations)
    geoms = [RouteGeometry(r['coordinates'], r['miles'], r['knots']) for r in raw_routes]
    all_checkpoints = []
    for geom in geoms:
        cps = []
        for mile in checkpoint_miles(geom.total_miles, interval):
            lat, lng = geom.point_at(mile)
            cps.append({'mile': mile, 'lat': lat, 'lng': lng, 'eta': departure + timedelta(seconds=geom.seconds_at(mile))})
        all_checkpoints.append(cps)

    # 3. Heatmap grid and the forecast window (one batch for checkpoints + grid)
    grid = corridor_grid(geoms, settings.HEATMAP_MAX_POINTS)
    dep_hour = (departure + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    last_eta = max(cp['eta'] for cps in all_checkpoints for cp in cps)
    window_end = max(dep_hour + timedelta(hours=settings.HEATMAP_HOURS), last_eta + timedelta(hours=1))
    # The window is rounded out (yesterday .. today+3/7/15 days) so searches on the same day reuse cached points
    # whatever departure time or load the user picks.
    today = datetime.now(timezone.utc).date()
    days_needed = (window_end.date() - today).days
    days_ahead = next((d for d in (3, 7, FORECAST_MAX_DAYS_AHEAD) if days_needed <= d), FORECAST_MAX_DAYS_AHEAD)
    start_date = today - timedelta(days=1)
    end_date = today + timedelta(days=days_ahead)

    t = time.perf_counter()
    points = {snap(cp['lat'], cp['lng']) for cps in all_checkpoints for cp in cps}
    points |= {snap(lat, lng) for lat, lng in grid}
    series = forecasts(sorted(points), start_date.isoformat(), end_date.isoformat())
    timings['weather_ms'] = _ms(t)

    # 4. Risk per checkpoint, miles by risk, score per route
    t = time.perf_counter()
    labelled = sorted(zip(raw_routes, geoms, all_checkpoints), key=lambda x: x[0]['seconds'])
    routes_out, scores, warnings = [], [], []
    for n, (raw, geom, cps) in enumerate(labelled):
        route_id = 'ABC'[n]
        checkpoints, levels = [], []
        for i, cp in enumerate(cps, start=1):
            reading = reading_at(series[snap(cp['lat'], cp['lng'])], cp['eta'])
            item = {'number': i, 'mile': round(cp['mile'], 1), 'lat': round(cp['lat'], 4), 'lng': round(cp['lng'], 4),
                    'eta': cp['eta'].isoformat(), 'is_destination': i == len(cps)}
            if reading is None:
                item.update(forecast_available=False, level=None, level_name='No forecast', wind_mph=None,
                            rain_in_hr=None, snow_in_hr=None, load_adjusted=False)
                levels.append(None)
            else:
                risk = assess(*reading, load_lb)
                item.update(forecast_available=True, level=risk.level, level_name=LEVEL_NAMES[risk.level],
                            wind_mph=round(reading[0], 1), rain_in_hr=round(reading[1], 2),
                            snow_in_hr=round(reading[2], 2), load_adjusted=risk.load_adjusted)
                levels.append(risk.level)
            checkpoints.append(item)

        risk_miles = miles_by_level([c['mile'] for c in cps], levels)
        minutes = raw['seconds'] / 60
        scores.append(RouteScore(route_id, risk_miles.no_travel, risk_miles.severe, risk_miles.high,
                                 risk_miles.average_risk, minutes))
        missing = sum(1 for c in checkpoints if not c['forecast_available'])
        if missing:
            warnings.append(f'Route {route_id}: {missing} checkpoint(s) arrive outside the forecast range '
                            f'(about {FORECAST_MAX_DAYS_AHEAD + 1} days). They are shown as "No forecast" and '
                            f'left out of the risk score.')
        routes_out.append({
            'id': route_id, 'via': raw['via'], 'distance_miles': round(raw['miles'], 1),
            'duration_minutes': round(minutes), 'arrival': (departure + timedelta(seconds=raw['seconds'])).isoformat(),
            'miles_by_level': {name: round(m, 1) for name, m in zip(('low', 'moderate', 'high', 'severe', 'no_travel'),
                                                                     risk_miles.by_level)},
            'unknown_miles': round(risk_miles.unknown, 1), 'average_risk': round(risk_miles.average_risk, 2),
            'worst_level': max((l for l in levels if l is not None), default=None),
            'geometry': {'type': 'LineString',
                         'coordinates': [[round(x, 4), round(y, 4)] for x, y in simplify_line(raw['coordinates'])]},
            'checkpoints': checkpoints,
        })

    ranked = rank(scores)
    for r in routes_out:
        r['recommended'] = r['id'] == ranked[0].route_id
    if len(routes_out) < 3:
        warnings.append(f'Only {len(routes_out)} distinct route(s) could be found for this trip.')
    timings['risk_ms'] = _ms(t)

    # 5. Heatmap: the risk level for every grid point and every hour 0..48 after departure, in one payload
    t = time.perf_counter()
    heat_levels = []
    for lat, lng in grid:
        s = series[snap(lat, lng)]
        row = []
        for hour in range(settings.HEATMAP_HOURS + 1):
            reading = reading_at(s, dep_hour + timedelta(hours=hour))
            row.append(-1 if reading is None else assess(*reading, load_lb).level)    # -1 = no forecast
        heat_levels.append(row)
    timings['heatmap_ms'] = _ms(t)

    result = {
        'request': {'origin': {'lat': origin[0], 'lng': origin[1], 'label': origin[2]},
                    'destination': {'lat': destination[0], 'lng': destination[1], 'label': destination[2]},
                    'departure': departure.isoformat(), 'load_lb': load_lb, 'interval_miles': interval},
        'routes': routes_out,
        'recommendation': {'route_id': ranked[0].route_id, 'reason': explain(ranked)},
        'heatmap': {'start_time': dep_hour.isoformat(), 'hours': settings.HEATMAP_HOURS + 1,
                    'points': [[round(lat, 3), round(lng, 3)] for lat, lng in grid], 'levels': heat_levels,
                    'level_names': list(LEVEL_NAMES)},
        'warnings': warnings,
        'meta': {'cached': False, 'elapsed_ms': 0, 'timings_ms': timings, 'weather_points': len(points)},
    }
    result['meta']['elapsed_ms'] = _ms(started)
    cache.set(key, result, settings.PLAN_CACHE_SECONDS)
    log.info('plan %s -> %s: %s ms (routing %s, weather %s, %d pts)', origin[2], destination[2],
             result['meta']['elapsed_ms'], timings['routing_ms'], timings['weather_ms'], len(points))
    return result
