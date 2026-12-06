from django.test import SimpleTestCase

from planner.domain.risk import (HIGH, LOW, MODERATE, NO_TRAVEL, RAIN_IN_HR, SEVERE, SNOW_IN_HR, WIND_MPH, assess,
                                 level_for, miles_by_level)


class ThresholdBoundaryTests(SimpleTestCase):
    """Every range includes its LOWER bound: a value equal to a threshold is in the higher level."""

    def check(self, thresholds, below_first):
        # just under each threshold stays in the lower level, exactly on it moves up
        self.assertEqual(level_for(below_first, thresholds), LOW)
        for level, t in enumerate(thresholds, start=1):
            self.assertEqual(level_for(t - 0.001, thresholds), level - 1, f'just under {t}')
            self.assertEqual(level_for(t, thresholds), level, f'exactly {t}')
            self.assertEqual(level_for(t + 0.001, thresholds), level, f'just over {t}')

    def test_wind(self):
        self.check(WIND_MPH, 0)
        self.assertEqual([level_for(v, WIND_MPH) for v in (24.9, 25, 34.9, 35, 44.9, 45, 54.9, 55, 90)],
                         [0, 1, 1, 2, 2, 3, 3, 4, 4])

    def test_rain(self):
        self.check(RAIN_IN_HR, 0)
        self.assertEqual([level_for(v, RAIN_IN_HR) for v in (0.09, 0.10, 0.24, 0.25, 0.49, 0.50, 0.99, 1.00, 2.5)],
                         [0, 1, 1, 2, 2, 3, 3, 4, 4])

    def test_snow(self):
        self.check(SNOW_IN_HR, 0)
        self.assertEqual([level_for(v, SNOW_IN_HR) for v in (0.4, 0.5, 0.9, 1.0, 1.9, 2.0, 2.9, 3.0, 5)],
                         [0, 1, 1, 2, 2, 3, 3, 4, 4])


class AssessTests(SimpleTestCase):
    def test_level_is_the_worst_of_wind_rain_snow(self):
        r = assess(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6, load_lb=20_000)
        self.assertEqual((r.wind_level, r.rain_level, r.snow_level, r.level), (LOW, HIGH, MODERATE, HIGH))
        self.assertFalse(r.load_adjusted)

    def test_calm_weather_is_low(self):
        self.assertEqual(assess(5, 0, 0, 80_000).level, LOW)

    def test_wind_55_is_no_travel_for_any_load(self):
        for load in (0, 10_000, 80_000):
            self.assertEqual(assess(55, 0, 0, load).level, NO_TRAVEL)

    def test_wind_45_to_54_with_load_over_30000_is_no_travel(self):
        self.assertEqual(assess(45, 0, 0, 30_001).level, NO_TRAVEL)
        self.assertEqual(assess(54.9, 0, 0, 60_000).level, NO_TRAVEL)
        self.assertTrue(assess(50, 0, 0, 31_000).load_adjusted)

    def test_wind_45_to_54_with_load_30000_or_less_stays_severe(self):
        self.assertEqual(assess(50, 0, 0, 30_000).level, SEVERE)      # the rule says "> 30,000"
        self.assertEqual(assess(50, 0, 0, 10_000).level, SEVERE)
        self.assertFalse(assess(50, 0, 0, 10_000).load_adjusted)

    def test_wind_35_to_44_with_load_over_40000_is_severe(self):
        self.assertEqual(assess(35, 0, 0, 40_001).level, SEVERE)
        self.assertEqual(assess(44.9, 0, 0, 80_000).level, SEVERE)
        self.assertTrue(assess(40, 0, 0, 41_000).load_adjusted)

    def test_wind_35_to_44_with_load_40000_or_less_stays_high(self):
        self.assertEqual(assess(40, 0, 0, 40_000).level, HIGH)        # the rule says "> 40,000"
        self.assertEqual(assess(40, 0, 0, 20_000).level, HIGH)

    def test_load_rules_never_lower_a_level(self):
        # heavy rain already No Travel; a 35-44 mph wind with a heavy load must not pull it down to Severe
        self.assertEqual(assess(40, 1.2, 0, 50_000).level, NO_TRAVEL)

    def test_load_does_not_matter_below_35_mph(self):
        self.assertEqual(assess(34.9, 0, 0, 80_000).level, MODERATE)


class MilesByLevelTests(SimpleTestCase):
    def test_each_checkpoint_covers_the_miles_since_the_previous_one(self):
        # checkpoints at 50, 100 and the destination at 120
        m = miles_by_level([50, 100, 120], [0, 3, 1])
        self.assertEqual(m.by_level, (50.0, 20.0, 0.0, 50.0, 0.0))
        self.assertEqual(m.known, 120)

    def test_average_risk_is_distance_weighted(self):
        m = miles_by_level([50, 100, 120], [0, 3, 1])
        self.assertAlmostEqual(m.average_risk, (0 * 50 + 3 * 50 + 1 * 20) / 120)

    def test_unknown_forecast_is_kept_separate_and_left_out_of_the_average(self):
        m = miles_by_level([50, 100], [2, None])
        self.assertEqual(m.unknown, 50)
        self.assertEqual(m.known, 50)
        self.assertEqual(m.average_risk, 2.0)
