"""Open-Meteo hourly forecast (free, no key). Batches many coordinates into few requests."""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from django.conf import settings

log = logging.getLogger(__name__)
CHUNK = 300     # coordinates per request (400 was accepted in testing; stay below it)


class WeatherError(Exception):
    pass


def _fetch_chunk(points, start_date, end_date):
    params = {
        'latitude': ','.join(f'{lat:.1f}' for lat, _ in points),
        'longitude': ','.join(f'{lng:.1f}' for _, lng in points),
        'hourly': 'wind_speed_10m,rain,showers,snowfall',
        'wind_speed_unit': 'mph', 'precipitation_unit': 'inch',     # the risk rules are in mph and inches
        'timezone': 'UTC', 'start_date': start_date, 'end_date': end_date,
    }
    started = time.perf_counter()
    try:
        r = requests.get(settings.WEATHER_URL, params=params, headers={'User-Agent': settings.HTTP_USER_AGENT},
                         timeout=60)
    except requests.RequestException as exc:
        raise WeatherError(f'Weather service unreachable: {exc.__class__.__name__}')
    log.info('Open-Meteo: %d points -> %s in %.2f s', len(points), r.status_code, time.perf_counter() - started)
    if r.status_code == 429:
        raise WeatherError('The free weather service is busy (rate limit reached). Wait a minute and search again.')
    if r.status_code != 200:
        raise WeatherError('The weather service rejected the request.')
    data = r.json()
    return data if isinstance(data, list) else [data]     # a single location comes back as a bare object


def fetch_hourly(points, start_date, end_date):
    """{(lat, lng): {'start': datetime, 'wind': [mph], 'rain': [in/hr], 'snow': [in/hr]}} for each point.

    `points` are (lat, lng) snapped to 0.1 degree. Values are None where the forecast has a gap.
    Rain is rain + showers; snow is the snowfall of that hour; wind is the 10 m sustained wind.
    """
    chunks = [points[i:i + CHUNK] for i in range(0, len(points), CHUNK)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda c: _fetch_chunk(c, start_date, end_date), chunks))
    result = {}
    for chunk, locations in zip(chunks, responses):
        for point, loc in zip(chunk, locations):
            h = loc['hourly']
            start = datetime.fromisoformat(h['time'][0]).replace(tzinfo=timezone.utc)
            rain = [None if a is None or b is None else a + b for a, b in zip(h['rain'], h['showers'])]
            result[point] = {'start': start, 'wind': h['wind_speed_10m'], 'rain': rain, 'snow': h['snowfall']}
    return result
