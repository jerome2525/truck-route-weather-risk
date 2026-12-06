"""Photon (OpenStreetMap) geocoder, US only. Used for the form's autocomplete."""
import logging

import requests
from django.conf import settings

log = logging.getLogger(__name__)
US_BBOX = '-125,24,-66.5,50'        # lower 48: minLon,minLat,maxLon,maxLat


class GeocodeError(Exception):
    pass


def search(text, limit=6):
    """List of {'label', 'lat', 'lng'} for a partial place name."""
    try:
        r = requests.get(settings.GEOCODER_URL, params={'q': text, 'limit': limit * 2, 'lang': 'en', 'bbox': US_BBOX},
                         headers={'User-Agent': settings.HTTP_USER_AGENT}, timeout=15)
    except requests.RequestException as exc:
        raise GeocodeError(f'Place search is unreachable: {exc.__class__.__name__}')
    if r.status_code != 200:
        raise GeocodeError('Place search is having problems. You can type "lat,lng" instead.')
    results, seen = [], set()
    for f in r.json().get('features', []):
        p = f.get('properties', {})
        if p.get('countrycode') != 'US':
            continue
        first = p.get('name') or ' '.join(x for x in (p.get('housenumber'), p.get('street')) if x)
        parts = [x for x in (first, p.get('city'), p.get('state')) if x]
        label = ', '.join(dict.fromkeys(parts))
        lng, lat = f['geometry']['coordinates']
        if label and label not in seen:
            seen.add(label)
            results.append({'label': label, 'lat': round(lat, 5), 'lng': round(lng, 5)})
    return results[:limit]
