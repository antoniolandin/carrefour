"""Check meaningful reference-price properties and incompatible inputs."""
import importlib.util
import math
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("item_prices",Path(__file__).with_name("10_item_price_comparison.py"))
prices=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prices)


def fixture():
    return [dict(basket=b,basket_id="1",basket_item="spaghetti",country=c,profile="test",
                 in_common_basket="yes",status="ok",unit_price_eur=str(p),qty_basis="kg",
                 product_name="test",match_label="equivalent",label_source="test",weekly_qty="0.5",
                 weekly_cost_eur=str(.5*p))
            for b in ("economy","brand") for c,p in zip(prices.COUNTRIES,(1,1,4,4))]


class ItemPriceTests(unittest.TestCase):
    def test_geometric_reference_and_percentage_meaning(self):
        rows,ranges=prices.build(fixture())
        self.assertEqual(len(rows),8)
        for r in rows:
            self.assertAlmostEqual(r["reference_price_eur"],2)
            self.assertAlmostEqual(r["difference_pct"],-50 if r["country"] in ("es","fr") else 100)
        for b in ("economy","brand"):
            self.assertAlmostEqual(math.prod(r["price_relative"] for r in rows if r["basket"]==b),1)
        self.assertTrue(all(r["highest_vs_lowest_pct"]==300 for r in ranges))

    def test_common_scale_conversion_does_not_change_percentages(self):
        original,_=prices.build(fixture())
        changed=fixture()
        for r in changed:
            r["unit_price_eur"]=str(float(r["unit_price_eur"])*10)
        scaled,_=prices.build(changed)
        for a,b in zip(original,scaled):
            self.assertAlmostEqual(a["difference_pct"],b["difference_pct"])
            self.assertAlmostEqual(10*a["reference_price_eur"],b["reference_price_eur"])

    def test_missing_country_mixed_units_and_nonpositive_prices_rejected(self):
        for problem in ("missing_country","mixed_units","zero_price"):
            rows=fixture()
            if problem=="missing_country":
                rows.pop()
            elif problem=="mixed_units":
                rows[0]["qty_basis"]="l"
            else:
                rows[0]["unit_price_eur"]="0"
            with self.assertRaises(ValueError):
                prices.build(rows)


if __name__=="__main__":
    unittest.main()
