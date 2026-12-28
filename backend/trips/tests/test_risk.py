from django.test import SimpleTestCase

from trips.services.risk import Level, Weather, assess, risk_index


def level(wind=0.0, rain=0.0, snow=0.0, load=10_000):
    return assess(Weather(wind, wind, rain, snow), load).level


class ThresholdTests(SimpleTestCase):
    def test_wind_table(self):
        for wind, expected in [(24.9, 0), (25, 1), (34.9, 1), (35, 2), (44.9, 2), (45, 3), (54.9, 3), (55, 4)]:
            self.assertEqual(level(wind=wind), expected, wind)

    def test_rain_table(self):
        for rain, expected in [(0.09, 0), (0.10, 1), (0.25, 2), (0.50, 3), (1.00, 3), (1.01, 4)]:
            self.assertEqual(level(rain=rain), expected, rain)

    def test_snow_table(self):
        for snow, expected in [(0.4, 0), (0.5, 1), (1.0, 2), (2.0, 3), (3.0, 3), (3.1, 4)]:
            self.assertEqual(level(snow=snow), expected, snow)

    def test_worst_condition_wins(self):
        found = assess(Weather(30, 40, 0.6, 0), 10_000)
        self.assertEqual((found.level, found.cause), (Level.SEVERE, "rain"))


class LoadRuleTests(SimpleTestCase):
    def test_55_mph_stops_any_load(self):
        self.assertEqual(level(wind=55, load=0), Level.NO_TRAVEL)

    def test_severe_wind_stops_loads_over_30000(self):
        self.assertEqual(level(wind=50, load=30_000), Level.SEVERE)
        self.assertEqual(level(wind=50, load=30_001), Level.NO_TRAVEL)

    def test_high_wind_is_severe_for_loads_over_40000(self):
        self.assertEqual(level(wind=40, load=40_000), Level.HIGH)
        self.assertEqual(level(wind=40, load=40_001), Level.SEVERE)

    def test_load_rules_do_not_touch_lower_wind_or_rain(self):
        self.assertEqual(level(wind=34, load=45_000), Level.MODERATE)
        self.assertEqual(level(rain=0.6, load=45_000), Level.SEVERE)

    def test_reports_when_the_load_raised_the_level(self):
        self.assertTrue(assess(Weather(50, 60, 0, 0), 35_000).load_raised)
        self.assertFalse(assess(Weather(50, 60, 0, 0), 20_000).load_raised)


class RiskIndexTests(SimpleTestCase):
    def test_whole_part_matches_the_level(self):
        for load in (10_000, 35_000, 45_000):
            for wind in range(0, 80):
                weather = Weather(wind, wind, 0, 0)
                self.assertEqual(min(4, int(risk_index(weather, load))), assess(weather, load).level, (wind, load))
