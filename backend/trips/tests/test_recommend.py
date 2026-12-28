from django.test import SimpleTestCase

from trips.services.recommend import Score, recommend, score
from trips.services.risk import Level


def make(severe=0, high=0, risk=0.0, minutes=600, blocked=0):
    return Score({Level.LOW: 0, Level.MODERATE: 0, Level.HIGH: high, Level.SEVERE: severe, Level.NO_TRAVEL: blocked}, risk, minutes)


class RecommendTests(SimpleTestCase):
    def test_order_of_preference(self):
        self.assertEqual(recommend([make(severe=10, minutes=500), make(severe=5, high=90, minutes=900)])[0], 1)
        self.assertEqual(recommend([make(high=10, minutes=500), make(high=5, risk=3, minutes=900)])[0], 1)
        self.assertEqual(recommend([make(risk=0.5, minutes=500), make(risk=0.2, minutes=900)])[0], 1)
        self.assertEqual(recommend([make(minutes=601), make(minutes=600)])[0], 1)

    def test_long_detour_does_not_win_on_a_diluted_average(self):
        """Seen on a real San Francisco to Portland trip: same High miles, 106 minutes longer."""
        self.assertEqual(recommend([make(high=50, risk=0.30, minutes=737), make(high=50, risk=0.24, minutes=842)])[0], 0)
        self.assertEqual(recommend([make(high=50, risk=0.40, minutes=737), make(high=50, risk=0.28, minutes=842)])[0], 1)

    def test_ties_are_settled(self):
        self.assertEqual(recommend([make(), make()]), (0, "It ties with another route on risk and time."))

    def test_compares_with_the_closest_rival(self):
        self.assertIn("against 10 h 30 min", recommend([make(minutes=700), make(minutes=600), make(minutes=630)])[1])

    def test_no_travel_route_is_never_recommended(self):
        self.assertEqual(recommend([make(blocked=1, minutes=100), make(severe=300)])[0], 1)
        self.assertIsNone(recommend([make(blocked=1), make(blocked=5)])[0])

    def test_reason_names_the_deciding_rule(self):
        self.assertIn("fewest Severe miles: 5 mi, against 10 mi", recommend([make(severe=10), make(severe=5)])[1])
        slower = make(severe=5, minutes=640)
        self.assertEqual(recommend([make(severe=10), slower])[1], "The fastest route saves 40 min but has more Severe miles (10 mi against 5 mi).")
        self.assertIn("crosses a No Travel stretch", recommend([make(blocked=3), slower])[1])
        self.assertIn("10 h 00 min, against 10 h 30 min", recommend([make(minutes=600), make(minutes=630)])[1])


class ScoreTests(SimpleTestCase):
    def test_each_checkpoint_covers_half_the_gap_on_each_side(self):
        found = score([(0, Level.LOW), (50, Level.HIGH), (100, Level.LOW), (120, Level.SEVERE)], 120, 100)
        self.assertEqual(found.miles_by_level[Level.HIGH], 50)
        self.assertEqual(found.miles_by_level[Level.SEVERE], 10)
        self.assertEqual(sum(found.miles_by_level.values()), 120)
        self.assertAlmostEqual(found.average_risk, (50 * 2 + 10 * 3) / 120)
