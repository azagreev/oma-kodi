import unittest
from decimal import Decimal

from model import compare_six_nights, contribution


class ModelTests(unittest.TestCase):
    def test_labor(self):
        result = contribution(15000, 3000, 4, 600)
        self.assertEqual((result.cash, result.after_labor, result.owner_hours),
                         (12000, 9600, 4))

    def test_helper_full_replacement_no_double_deduction(self):
        for quote, expected in ((2400, 9600), (1800, 10200)):
            with self.subTest(quote=quote):
                result = contribution(15000, 3000, 4, 600,
                                      helper_hours=4, helper_cost=quote)
                self.assertEqual((result.cash, result.after_labor, result.owner_hours),
                                 (expected, expected, 0))

    def test_helper_partial_replacement(self):
        result = contribution(15000, 3000, 4, 600,
                              helper_hours=2, helper_cost=1200)
        self.assertEqual((result.cash, result.after_labor, result.owner_hours),
                         (10800, 9600, 2))

    def test_turns_equal_revenue_and_explicit_costs(self):
        comparison = compare_six_nights()
        short, long = comparison.short, comparison.long
        self.assertEqual((short.nights, long.nights), (6, 6))
        self.assertEqual((short.stays, long.stays), (3, 1))
        self.assertEqual((short.cleanings, long.cleanings), (3, 1))
        self.assertEqual((short.revenue, long.revenue), (18000, 18000))
        self.assertEqual((short.cash_costs, long.cash_costs), (3000, 2000))
        self.assertEqual((short.result.owner_hours, long.result.owner_hours), (6, 2))
        self.assertEqual((short.result.cash, short.result.after_labor), (15000, 11400))
        self.assertEqual((long.result.cash, long.result.after_labor), (16000, 14800))
        self.assertEqual(comparison.max_discount, 1000)

    def test_alternative_keeps_three_stays_and_frees_all_owner_hours(self):
        comparison = compare_six_nights()
        plan = comparison.alternative
        self.assertEqual((plan.nights, plan.stays, plan.cleanings), (6, 3, 3))
        self.assertEqual(plan.revenue, comparison.short.revenue)
        self.assertEqual((plan.result.cash, plan.result.after_labor,
                          plan.result.owner_hours), (11400, 11400, 0))
        self.assertEqual(comparison.short.result.cash - plan.result.cash, 3600)

    def test_discount_before_at_after_cash_threshold(self):
        for discount, delta, cash, labor in ((999, 1, 15001, 13801),
                                            (1000, 0, 15000, 13800),
                                            (1001, -1, 14999, 13799)):
            with self.subTest(discount=discount):
                comparison = compare_six_nights(discount)
                self.assertEqual(comparison.max_discount, 1000)
                self.assertEqual(comparison.cash_delta, delta)
                self.assertEqual((comparison.long.result.cash,
                                  comparison.long.result.after_labor), (cash, labor))
                self.assertEqual(bool(comparison.warning), delta < 0)

    def test_cash_counterexample_despite_more_free_time(self):
        comparison = compare_six_nights(1001)
        short, long = comparison.short.result, comparison.long.result
        self.assertEqual(short.owner_hours - long.owner_hours, 4)
        self.assertEqual(long.cash - short.cash, -1)
        self.assertEqual(long.after_labor - short.after_labor, 2399)
        self.assertIn("Cash contribution falls", comparison.warning)

    def test_missing_values_and_missing_helper_quote(self):
        with self.assertRaises(TypeError):
            contribution(15000, 3000, 4)
        with self.assertRaises(ValueError):
            contribution(15000, 3000, 4, 600, helper_hours=2)
        with self.assertRaises(ValueError):
            contribution(15000, 3000, 4, 600, helper_cost=2400)

    def test_invalid_values_in_every_numeric_position(self):
        valid = dict(revenue=15000, cash_costs=3000, hours=4, hourly_rate=600,
                     helper_hours=2, helper_cost=1200)
        for name in valid:
            for value in (None, True, "1", -1, float("nan"), float("inf")):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        contribution(**(valid | {name: value}))

    def test_helper_cannot_replace_more_than_required(self):
        with self.assertRaises(ValueError):
            contribution(15000, 3000, 4, 600, helper_hours=5, helper_cost=2400)

    def test_invalid_discount_and_full_discount_boundary(self):
        for value in (None, True, "1000", -1, float("nan"), float("inf"), 18001):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    compare_six_nights(value)
        self.assertEqual(compare_six_nights(18000).long.revenue, 0)

    def test_fractional_values_and_legitimate_loss(self):
        result = contribution(Decimal("1"), Decimal("0.1"),
                              Decimal("0.5"), Decimal("0.2"))
        self.assertEqual((result.cash, result.after_labor),
                         (Decimal("0.9"), Decimal("0.8")))
        loss = contribution(0, 10, 0, 600)
        self.assertEqual((loss.cash, loss.after_labor), (-10, -10))


if __name__ == "__main__":
    unittest.main()
