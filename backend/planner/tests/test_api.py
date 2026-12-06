"""API tests: the routing API and the weather API are mocked, everything else is real."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import numpy as np
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from planner.domain.geo import haversine_miles
from planner.integrations.ors import RoutingError

CHICAGO = {'lat': 41.8781, 'lng': -87.6298, 'label': 'Chicago, IL'}
DENVER = {'lat': 39.7392, 'lng': -104.9903, 'label': 'Denver, CO'}


def fake_fetch_route(coordinates):
    """A straight line through the given [lng, lat] points at 50 mph, with a few steps."""
    pts = [coordinates[0]]
    for a, b in zip(coordinates, coordinates[1:]):
        for t in np.linspace(0, 1, 60)[1:]:
            pts.append([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t])
    arr = np.array(pts)
    miles = float(haversine_miles(arr[:-1, 1], arr[:-1, 0], arr[1:, 1], arr[1:, 0]).sum())
    knots = [(i, (i / (len(pts) - 1)) * miles / 50 * 3600) for i in range(0, len(pts), 20)] + [(len(pts) - 1, miles / 50 * 3600)]
    return {'coordinates': pts, 'miles': miles, 'seconds': miles / 50 * 3600, 'knots': knots}


def make_weather(wind_west_of=None, wind_mph=50.0):
    """Calm everywhere, except windy west of a longitude (to trigger the load rules)."""
    def fake(points, start_date, end_date):
        start = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
        hours = (datetime.fromisoformat(end_date) - datetime.fromisoformat(start_date)).days * 24 + 24
        out = {}
        for lat, lng in points:
            windy = wind_west_of is not None and lng < wind_west_of
            out[(lat, lng)] = {'start': start, 'wind': [wind_mph if windy else 5.0] * hours,
                               'rain': [0.0] * hours, 'snow': [0.0] * hours}
        return out
    return fake


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(SERVER_NAME='localhost')
        self.departure = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()

    def body(self, **over):
        body = {'origin': CHICAGO, 'destination': DENVER, 'departure': self.departure, 'load_lb': 20_000,
                'interval_miles': 50}
        body.update(over)
        return body

    def post(self, body, weather=None):
        with patch('planner.services.routes.fetch_route', side_effect=fake_fetch_route), \
                patch('planner.services.weather.fetch_hourly', side_effect=weather or make_weather()):
            return self.client.post('/api/plan/', body, format='json')

    def test_returns_three_routes_with_checkpoints_risk_and_a_recommendation(self):
        r = self.post(self.body())
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual([x['id'] for x in data['routes']], ['A', 'B', 'C'])
        self.assertEqual(sum(x['recommended'] for x in data['routes']), 1)
        self.assertEqual(data['recommendation']['route_id'], next(x['id'] for x in data['routes'] if x['recommended']))
        self.assertTrue(data['recommendation']['reason'])
        for route in data['routes']:
            self.assertEqual(route['geometry']['type'], 'LineString')
            cps = route['checkpoints']
            self.assertTrue(cps[-1]['is_destination'])
            self.assertAlmostEqual(cps[-1]['mile'], route['distance_miles'], delta=0.1)
            self.assertEqual([c['number'] for c in cps], list(range(1, len(cps) + 1)))
            self.assertAlmostEqual(sum(route['miles_by_level'].values()), route['distance_miles'], delta=0.5)
            etas = [c['eta'] for c in cps]
            self.assertEqual(etas, sorted(etas))          # ETAs only move forward in time

    def test_calm_weather_is_all_low(self):
        data = self.post(self.body()).json()
        self.assertTrue(all(x['worst_level'] == 0 and x['average_risk'] == 0 for x in data['routes']))

    def test_heavy_load_turns_severe_wind_into_no_travel_but_a_light_load_does_not(self):
        windy = make_weather(wind_west_of=-95.0, wind_mph=50.0)     # 45-54 mph over the western half
        light = self.post(self.body(load_lb=20_000), weather=windy).json()
        self.assertTrue(all(r['miles_by_level']['no_travel'] == 0 and r['miles_by_level']['severe'] > 0 for r in light['routes']))
        cache.clear()
        heavy = self.post(self.body(load_lb=35_000), weather=windy).json()
        self.assertTrue(all(r['miles_by_level']['no_travel'] > 0 for r in heavy['routes']))
        flagged = [c for r in heavy['routes'] for c in r['checkpoints'] if c['load_adjusted']]
        self.assertTrue(flagged)

    def test_heatmap_is_one_payload_with_49_hours_per_point(self):
        h = self.post(self.body()).json()['heatmap']
        self.assertEqual(h['hours'], 49)
        self.assertEqual(len(h['points']), len(h['levels']))
        self.assertTrue(all(len(row) == 49 for row in h['levels']))
        self.assertLessEqual(len(h['points']), 240)

    def test_weather_is_requested_in_one_batched_call(self):
        with patch('planner.services.routes.fetch_route', side_effect=fake_fetch_route), \
                patch('planner.services.weather.fetch_hourly', side_effect=make_weather()) as weather:
            self.client.post('/api/plan/', self.body(), format='json')
        self.assertEqual(weather.call_count, 1)

    def test_repeat_request_is_served_from_cache_without_calling_the_apis(self):
        self.post(self.body())
        with patch('planner.services.routes.fetch_route') as route, patch('planner.services.weather.fetch_hourly') as wx:
            r = self.client.post('/api/plan/', self.body(), format='json')
        self.assertTrue(r.json()['meta']['cached'])
        route.assert_not_called()
        wx.assert_not_called()

    def test_a_different_departure_reuses_the_cached_routes(self):
        self.post(self.body())
        later = (datetime.now(timezone.utc) + timedelta(hours=9)).isoformat()
        with patch('planner.services.routes.fetch_route') as route, \
                patch('planner.services.weather.fetch_hourly', side_effect=make_weather()):
            r = self.client.post('/api/plan/', self.body(departure=later), format='json')
        self.assertEqual(r.status_code, 200)
        route.assert_not_called()

    def test_eta_beyond_the_forecast_is_reported_not_guessed(self):
        # a forecast that stops after 6 hours: later checkpoints must say "No forecast"
        def short(points, start_date, end_date):
            full = make_weather()(points, start_date, end_date)
            for s in full.values():
                dep = datetime.fromisoformat(self.departure)
                keep = max(int((dep - s['start']).total_seconds() // 3600) + 6, 1)
                for k in ('wind', 'rain', 'snow'):
                    s[k] = s[k][:keep]
            return full
        data = self.post(self.body(), weather=short).json()
        cps = data['routes'][0]['checkpoints']
        self.assertTrue(cps[0]['forecast_available'])
        self.assertFalse(cps[-1]['forecast_available'])
        self.assertIsNone(cps[-1]['level'])
        self.assertGreater(data['routes'][0]['unknown_miles'], 0)
        self.assertTrue(any('forecast' in w for w in data['warnings']))

    def test_validation_errors_are_400_with_a_message(self):
        for bad in (self.body(load_lb=-5), self.body(load_lb='heavy'), self.body(interval_miles=30),
                    self.body(origin={'lat': 48.85, 'lng': 2.35}),           # Paris
                    self.body(departure='2020-01-01T00:00:00Z'),
                    self.body(departure=(datetime.now(timezone.utc) + timedelta(days=40)).isoformat()),
                    self.body(destination=CHICAGO)):
            r = self.post(bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertTrue(r.json()['error'])

    def test_routing_failure_is_reported_with_its_status(self):
        with patch('planner.services.routes.fetch_route', side_effect=RoutingError('Routing is down', 503)):
            r = self.client.post('/api/plan/', self.body(), format='json')
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()['error'], 'Routing is down')

    def test_geocode_needs_three_characters(self):
        self.assertEqual(self.client.get('/api/geocode/?q=de').json(), {'results': []})

    def test_geocode_returns_places(self):
        places = [{'label': 'Denver, Colorado', 'lat': 39.74, 'lng': -104.98}]
        with patch('planner.api.views.search', return_value=places):
            r = self.client.get('/api/geocode/?q=denver')
        self.assertEqual(r.json()['results'], places)
