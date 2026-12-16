"""Financial and coverage checks using deliberately unequal profile coverage."""
import importlib.util
import math
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("basket_analysis", Path(__file__).with_name("07_basket_analysis.py"))
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class BasketComparisonTests(unittest.TestCase):
    def setUp(self):
        self.master = []
        for item in ("spaghetti", "rice"):
            for profile, price in (("private_label", 2), ("leading_brand", 4)):
                for country in analysis.COUNTRIES:
                    # Brand rice is missing in Italy; it must not affect a direct comparison.
                    if (item, profile, country) == ("rice", "leading_brand", "it"):
                        continue
                    self.master.append(dict(basket_item=item, profile=profile, country=country,
                                            comparable="yes", qty_basis="kg", unit_price_eur=str(price),
                                            match_label="equivalent", label_source="test", product_name=item))

    def same_items(self, master=None):
        master = self.master if master is None else master
        coverage, _ = analysis.analyse(master)
        common = analysis.compare_profiles(coverage)
        lines, summary = analysis.analyse(master, common_items=common)
        return common, lines, summary

    def test_intersection_and_profile_costs(self):
        lines, summary = analysis.analyse(self.master)
        self.assertEqual({r["basket"]: r["lines_in_common_basket"] for r in summary},
                         {"economy": 2, "brand": 1})
        common, lines, summary = self.same_items()
        self.assertEqual(common, {"spaghetti"})
        for country in analysis.COUNTRIES:
            sets = [{r["basket_item"] for r in lines if r["country"] == country and
                     r["basket"] == b and r["in_common_basket"] == "yes"} for b in analysis.BASKETS]
            self.assertEqual(sets, [{"spaghetti"}, {"spaghetti"}])
        for r in summary:
            cost = 0.5 if r["basket"] == "economy" else 1  # 0.25 kg at 2 or 4 EUR/kg
            self.assertEqual(r["weekly_cost_eur"], cost)
            self.assertEqual(r["annual_cost_eur"], cost * 52)
            self.assertEqual(r["income_burden_pct"], round(100 * cost * 52 / analysis.MEDIAN_INCOME[r["country"]], 2))
        for r in analysis.profile_premiums(lines):
            self.assertEqual((r["brand_extra_cost_eur"], r["brand_extra_cost_pct"]), (0.5, 100))

    def test_missing_country_or_wrong_basis_cannot_enter_either_profile(self):
        for change in ("missing", "wrong_basis"):
            altered = [dict(r) for r in self.master]
            row = next(r for r in altered if (r["basket_item"], r["profile"], r["country"]) ==
                       ("spaghetti", "private_label", "ro"))
            row.update(comparable="no") if change == "missing" else row.update(qty_basis="l")
            common, lines, summary = self.same_items(altered)
            self.assertEqual(common, set())
            self.assertTrue(all(r["weekly_cost_eur"] == "" for r in summary))
            self.assertTrue(all(r["brand_extra_cost_pct"] == "" for r in analysis.profile_premiums(lines)))

    def test_quantity_sensitivity_does_not_change_relative_price_index(self):
        _, _, original = self.same_items()
        quantities = dict(analysis.WEEKLY_QTY, spaghetti=(0.5, "kg"))
        with patch.object(analysis, "WEEKLY_QTY", quantities):
            _, lines, scaled = self.same_items()
        for before, after in zip(original, scaled):
            self.assertEqual(after["weekly_cost_eur"], 2 * before["weekly_cost_eur"])
            self.assertEqual(after["price_index"], before["price_index"])
        self.assertTrue(all(r["brand_extra_cost_pct"] == 100 for r in analysis.profile_premiums(lines)))

    def test_premiums_reject_unequal_contents(self):
        lines, _ = analysis.analyse(self.master)
        with self.assertRaises(ValueError):
            analysis.profile_premiums(lines)


if __name__ == "__main__":
    unittest.main()
