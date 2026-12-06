from django.test import SimpleTestCase

from planner.domain.ranking import RouteScore, explain, rank


def score(rid, no_travel=0, severe=0, high=0, avg=0.0, minutes=600):
    return RouteScore(rid, no_travel, severe, high, avg, minutes)


def order(*scores):
    return [s.route_id for s in rank(list(scores))]


class RankingOrderTests(SimpleTestCase):
    def test_any_no_travel_miles_go_last_even_if_everything_else_is_better(self):
        self.assertEqual(order(score('A', no_travel=5, avg=0.0, minutes=100), score('B', severe=200, avg=3.0, minutes=900)),
                         ['B', 'A'])

    def test_fewest_severe_miles_beats_high_miles_and_time(self):
        self.assertEqual(order(score('A', severe=40, high=0, minutes=100), score('B', severe=0, high=300, minutes=900)),
                         ['B', 'A'])

    def test_fewest_high_miles_decides_when_severe_ties(self):
        self.assertEqual(order(score('A', high=80, avg=0.1, minutes=100), score('B', high=20, avg=0.9, minutes=900)),
                         ['B', 'A'])

    def test_lowest_average_risk_decides_when_severe_and_high_tie(self):
        self.assertEqual(order(score('A', avg=1.2, minutes=100), score('B', avg=0.4, minutes=900)), ['B', 'A'])

    def test_shortest_time_decides_when_all_else_ties(self):
        self.assertEqual(order(score('A', minutes=700), score('B', minutes=650), score('C', minutes=800)),
                         ['B', 'A', 'C'])

    def test_tiny_float_noise_counts_as_a_tie(self):
        # 0.04 severe miles and 0.004 of average risk are rounding noise: time must decide
        self.assertEqual(order(score('A', severe=0.04, avg=0.504, minutes=700), score('B', severe=0.0, avg=0.5, minutes=650)),
                         ['B', 'A'])

    def test_the_full_chain_in_one_case(self):
        ranked = order(score('A', no_travel=1), score('B', severe=10), score('C', high=10), score('D', avg=0.5),
                       score('E', minutes=999))
        self.assertEqual(ranked, ['E', 'D', 'C', 'B', 'A'])

    def test_full_tie_keeps_input_order(self):
        self.assertEqual(order(score('A'), score('B')), ['A', 'B'])


class ExplainTests(SimpleTestCase):
    def test_severe_miles_reason_mentions_the_runner_up_and_the_time_cost(self):
        ranked = rank([score('A', severe=42, minutes=600), score('B', severe=0, minutes=618)])
        self.assertEqual(explain(ranked), 'Route B: 0 severe miles vs 42 on Route A, only 18 min slower than the fastest (Route A).')

    def test_fastest_winner(self):
        ranked = rank([score('A', severe=0, minutes=600), score('B', severe=30, minutes=650)])
        self.assertIn('0 severe miles vs 30 on Route B and it is also the fastest', explain(ranked))

    def test_all_equal_weather(self):
        ranked = rank([score('A', minutes=600), score('B', minutes=700)])
        self.assertIn('same weather risk', explain(ranked))

    def test_tie_with_the_runner_up_but_not_with_every_route(self):
        ranked = rank([score('A', minutes=600), score('B', minutes=650), score('C', severe=20, minutes=500)])
        self.assertEqual(explain(ranked), 'Route A: same weather risk as Route B, but 50 min faster.')

    def test_no_travel_reason(self):
        ranked = rank([score('A', no_travel=12), score('B', minutes=900)])
        self.assertIn('avoids No Travel weather', explain(ranked))
