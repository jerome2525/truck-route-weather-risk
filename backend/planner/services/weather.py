"""Forecasts for many points, cached per point so repeat searches are instant."""
from django.conf import settings
from django.core.cache import cache

from planner.integrations.openmeteo import fetch_hourly

# Open-Meteo's free tier counts every coordinate as one call (600 a minute), and its models are about 7-11 km
# (0.1 degree) wide. Snapping to 0.1 degree loses nothing real, and lets neighbouring checkpoints, the three
# routes and the heatmap grid share forecast points.
SNAP_DECIMALS = 1


def snap(lat, lng):
    return (round(lat, SNAP_DECIMALS), round(lng, SNAP_DECIMALS))


def forecasts(points, start_date, end_date):
    """{(lat, lng): series} for snapped points. Only points missing from the cache are requested, in one batch."""
    wanted = {snap(lat, lng) for lat, lng in points}
    result, missing = {}, []
    for p in wanted:
        hit = cache.get(f'wx:{p[0]}:{p[1]}:{start_date}:{end_date}')
        if hit is not None:
            result[p] = hit
        else:
            missing.append(p)
    if missing:
        fresh = fetch_hourly(sorted(missing), start_date, end_date)
        for p, series in fresh.items():
            cache.set(f'wx:{p[0]}:{p[1]}:{start_date}:{end_date}', series, settings.WEATHER_CACHE_SECONDS)
        result.update(fresh)
    return result


def reading_at(series, when):
    """(wind_mph, rain_in_hr, snow_in_hr) for the forecast hour nearest `when`, or None if the forecast does
    not cover that time (before the window, after the forecast range, or a gap in the data)."""
    index = round((when - series['start']).total_seconds() / 3600)
    if not 0 <= index < len(series['wind']):
        return None
    wind, rain, snow = series['wind'][index], series['rain'][index], series['snow'][index]
    if wind is None or rain is None or snow is None:
        return None
    return wind, rain, snow
