"""Checks for period selection, annual base and currency-separated arithmetic."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("inflation", Path(__file__).with_name("08_inflation.py"))
inflation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inflation)


def source_fixture():
    months = [f"2024-{m:02d}" for m in range(1, 13)] + ["2026-10", "2026-11"]
    data = dict(id=["freq", "unit", "coicop18", "geo", "time"], size=[1, 1, 1, 4, len(months)],
                dimension={}, value={}, status={})
    for key, values in (("freq", ["M"]), ("unit", ["I25"]), ("coicop18", ["CP01"]),
                        ("geo", ["ES", "FR", "IT", "RO"]), ("time", months)):
        data["dimension"][key] = {"category": {"index": {v: i for i,v in enumerate(values)}}}
    for i,c in enumerate(inflation.COUNTRIES):
        for j,t in enumerate(months):
            data["value"][str(i * len(months) + j)] = 100 if t.startswith("2024") else (110 if t.endswith("10") else 120)
        key = str(i * len(months) + 13)
        if c == "ro":
            data["value"].pop(key)
        else:
            data["status"][key] = "e"
    return data


class InflationTests(unittest.TestCase):
    def test_select_latest_common_non_estimated_month(self):
        month, factors = inflation.hicp_factors(source_fixture())
        self.assertEqual(month, "2026-10")
        for f in factors.values():
            self.assertAlmostEqual(f["factor"], 1.1)

    def test_rebasing_does_not_change_factors(self):
        d = source_fixture()
        _, before = inflation.hicp_factors(d)
        d["value"] = {key: value * 10 for key,value in d["value"].items()}
        _, after = inflation.hicp_factors(d)
        self.assertEqual([f["factor"] for f in before.values()], [f["factor"] for f in after.values()])

    def test_missing_base_month_and_missing_target_fail(self):
        d = source_fixture()
        d["value"].pop("0")
        with self.assertRaisesRegex(ValueError, "twelve"):
            inflation.hicp_factors(d)
        d = source_fixture()
        d["value"].pop("12")  # Spain October, with only estimated November remaining
        with self.assertRaisesRegex(ValueError, "No common"):
            inflation.hicp_factors(d)

    def test_local_currency_ratio_and_inflation_are_separate(self):
        lines = [dict(country="ro", basket="economy", basket_item="spaghetti", profile="private_label",
                      in_common_basket="yes", weekly_qty="0.5", qty_basis="kg", unit_price_eur="4")]
        # 10 RON for 500g, consuming 500g/week -> 520 RON/year; income 1000 RON.
        master = [dict(basket_item="spaghetti", profile="private_label", country="ro", comparable="yes",
                       qty_basis="kg", currency="RON", price_local="10", total_qty="0.5", unit_price_eur="4")]
        original = round(100 * 104 / inflation.MEDIAN_INCOME["ro"], 2)
        summaries = [dict(country="ro", basket="economy", lines_in_common_basket="1",
                          comparison_scope="test", income_burden_pct=original)]
        def result(factor):
            return inflation.calculate(lines, summaries, master, {"ro": 1000}, "2026-10",
                                       {"ro": dict(base=100, target=100*factor, factor=factor, flags="")},
                                       quantities={"spaghetti": (0.5, "kg")})[0]
        row = result(1.1)
        self.assertAlmostEqual(row["annual_cost_2024_food_prices_local"], 520/1.1, places=4)
        self.assertEqual(row["median_income_2024_local"], 1000)
        self.assertNotIn("indexed_income_benchmark_local", row)
        self.assertEqual(row["unadjusted_local_income_burden_pct"], 52)
        self.assertAlmostEqual(row["adjusted_income_burden_pct"], 52 / 1.1, places=4)
        self.assertEqual(result(1)["adjusted_income_burden_pct"], 52)
        self.assertGreater(result(.9)["adjusted_income_burden_pct"], 52)
        # A different euro conversion affects the EUR comparison, never the RON adjustment.
        master[0]["unit_price_eur"] = lines[0]["unit_price_eur"] = "8"
        summaries[0]["income_burden_pct"] = round(100 * 208 / inflation.MEDIAN_INCOME["ro"], 2)
        self.assertEqual(result(1.1)["adjusted_income_burden_pct"], row["adjusted_income_burden_pct"])


if __name__ == "__main__":
    unittest.main()
