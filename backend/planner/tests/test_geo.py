import math

from django.test import SimpleTestCase

from planner.domain.alternatives import side_candidates
from planner.domain.geo import RouteGeometry, checkpoint_miles, haversine_miles, overlap_fraction, simplify_line


class CheckpointMilesTests(SimpleTestCase):
    def test_every_interval_then_the_destination(self):
        self.assertEqual(checkpoint_miles(120.0, 50), [50.0, 100.0, 120.0])
        self.assertEqual(checkpoint_miles(93.2, 25), [25.0, 50.0, 75.0, 93.2])

    def test_short_trip_has_just_the_destination(self):
        self.assertEqual(checkpoint_miles(8.0, 10), [8.0])

    def test_a_checkpoint_within_a_mile_of_the_destination_is_dropped(self):
        self.assertEqual(checkpoint_miles(100.4, 50), [50.0, 100.4])
        self.assertEqual(checkpoint_miles(100.0, 10)[-2:], [90.0, 100.0])


class RouteGeometryTests(SimpleTestCase):
    def setUp(self):
        # a straight line due east along the equator, 3 points, roughly 69 miles per degree
        self.geom = RouteGeometry([[0, 0], [1, 0], [2, 0]], miles=138.0, knots=[(0, 0.0), (1, 3600.0), (2, 10800.0)])

    def test_miles_are_scaled_to_the_routing_apis_total(self):
        self.assertAlmostEqual(self.geom.cum[-1], 138.0, places=6)

    def test_eta_follows_the_routes_own_step_times_not_a_straight_line(self):
        # first half takes 1 h, second half 2 h: at mile 69 it is 1 h in, at mile 103.5 it is 2 h in
        self.assertAlmostEqual(self.geom.seconds_at(69.0), 3600.0, delta=5)
        self.assertAlmostEqual(self.geom.seconds_at(103.5), 7200.0, delta=5)
        self.assertAlmostEqual(self.geom.seconds_at(138.0), 10800.0, delta=1)

    def test_point_at_interpolates_along_the_line(self):
        lat, lng = self.geom.point_at(69.0)
        self.assertAlmostEqual(lng, 1.0, places=2)
        self.assertAlmostEqual(lat, 0.0, places=4)


class HelpersTests(SimpleTestCase):
    def test_haversine_chicago_to_denver(self):
        self.assertAlmostEqual(float(haversine_miles(41.8781, -87.6298, 39.7392, -104.9903)), 920, delta=10)

    def test_simplify_keeps_ends_and_drops_collinear_points(self):
        line = [[0, 0], [1, 0.0001], [2, 0], [3, 5], [4, 0]]
        out = simplify_line(line, tolerance_deg=0.01)
        self.assertEqual(out[0], [0, 0])
        self.assertEqual(out[-1], [4, 0])
        self.assertIn([3, 5], out)
        self.assertNotIn([1, 0.0001], out)

    def test_overlap_fraction(self):
        import numpy as np
        a = np.array([[0.0, 0.0], [0.0, 0.5], [0.0, 1.0]])
        self.assertEqual(overlap_fraction(a, a), 1.0)
        self.assertEqual(overlap_fraction(a, a + [5.0, 0.0]), 0.0)


class ViaPointTests(SimpleTestCase):
    CITIES = [
        {'name': 'North Town', 'state': 'XX', 'lat': 41.0, 'lng': -95.0},   # well north of the line
        {'name': 'South Town', 'state': 'XX', 'lat': 37.0, 'lng': -95.0},   # well south
        {'name': 'Too Far', 'state': 'XX', 'lat': 50.0, 'lng': -95.0},
        {'name': 'Too Early', 'state': 'XX', 'lat': 41.0, 'lng': -81.0},
    ]

    def test_one_candidate_per_side_chosen_from_the_middle_of_the_trip(self):
        sides = side_candidates((39.0, -105.0), (39.0, -85.0), self.CITIES)
        names = {s: [c['name'] for c in sides[s]] for s in sides}
        self.assertEqual(sorted(sum(names.values(), [])), ['North Town', 'South Town'])
        self.assertNotEqual(names['left'], names['right'])

    def test_a_side_without_a_city_gets_two_synthetic_detour_points_of_growing_width(self):
        sides = side_candidates((39.0, -105.0), (39.0, -85.0), [self.CITIES[0]])
        with_city = [s for s in sides.values() if any('detour' not in c['label'] for c in s)]
        synthetic = [s for s in sides.values() if all('detour' in c['label'] for c in s)]
        self.assertEqual((len(with_city), len(synthetic)), (1, 1))
        first, second = synthetic[0]
        self.assertTrue(math.isfinite(first['lat']) and math.isfinite(second['lat']))
        # the second step is farther from the straight line (the line runs along latitude 39)
        self.assertGreater(abs(second['lat'] - 39.0), abs(first['lat'] - 39.0))
