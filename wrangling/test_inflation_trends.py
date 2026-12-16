"""Check annual-average normalisation and honest handling of missing months."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("trends",Path(__file__).with_name("11_inflation_trends.py"))
trends=importlib.util.module_from_spec(spec)
spec.loader.exec_module(trends)


def fixture():
    months=trends.months_between("2024-01","2026-11")
    d=dict(id=["freq","unit","coicop18","geo","time"],size=[1,1,1,4,len(months)],dimension={},value={},status={})
    for k,values in (("freq",["M"]),("unit",["I25"]),("coicop18",["CP01"]),
                     ("geo",["ES","FR","IT","RO"]),("time",months)):
        d["dimension"][k]={"category":{"index":{v:i for i,v in enumerate(values)}}}
    for i,c in enumerate(trends.COUNTRIES):
        for j,t in enumerate(months):
            key=str(i*len(months)+j)
            if t=="2026-11":
                if c!="ro":
                    d["value"][key]=100+j
                    d["status"][key]="e"
            else:
                d["value"][key]=100+j
    return d


class InflationTrendTests(unittest.TestCase):
    def test_reference_is_full_year_average_not_january(self):
        rows,target=trends.build(fixture())
        self.assertEqual(target,"2026-10")
        self.assertEqual(len(rows),136)
        self.assertFalse(any(r["month"]=="2026-11" for r in rows))
        for country in trends.COUNTRIES:
            base=[r["normalised_index"] for r in rows if r["country"]==country and r["month"].startswith("2024-")]
            self.assertAlmostEqual(sum(base)/12,100)
        self.assertNotEqual(rows[0]["normalised_index"],100)

    def test_missing_and_estimated_internal_points_remain_gaps(self):
        for change in ("missing","estimated"):
            data=fixture()
            # Spain March 2025; keep observations on either side and the target intact.
            if change=="missing":
                data["value"].pop("14")
            else:
                data["status"]["14"]="e"
            rows,_=trends.build(data)
            point=next(r for r in rows if r["country"]=="es" and r["month"]=="2025-03")
            self.assertEqual(point["normalised_index"],"")
            self.assertNotEqual(point["plot_status"],"observed")
            self.assertTrue(all(r["normalised_index"]!="" for r in rows if r["country"]=="es" and r["month"] in ("2025-02","2025-04")))

    def test_source_reference_rescaling_preserves_trends(self):
        d=fixture()
        original,_=trends.build(d)
        d["value"]={k:v*10 for k,v in d["value"].items()}
        rescaled,_=trends.build(d)
        for a,b in zip(original,rescaled):
            self.assertAlmostEqual(a["normalised_index"],b["normalised_index"])


if __name__=="__main__":
    unittest.main()
