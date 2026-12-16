"""Express observed basket costs at estimated 2024 food-price levels.
Uses national food/non-alcoholic beverage HICP; keeps observed 2024 income.
Offline: python3 wrangling/08_inflation.py. Not historical SKU prices or actual 2026 affordability.
"""
import csv
import hashlib
import json
import math
from pathlib import Path

from config import ANNUALISATION_WEEKS, DATA, INCOME_REFERENCE_YEAR, INCOME_SURVEY_YEAR, MEDIAN_INCOME, ROOT, WEEKLY_QTY

COUNTRIES = ("es", "fr", "it", "ro")
REQUESTED_MONTH = "2026-11"
EXTERNAL = DATA / "external"
HICP_PATH = EXTERNAL / "hicp_food_2024_2026.json"
RON_PATH = EXTERNAL / "ilc_di03_income_2025_ro_nac.json"
FIELDS = ["comparison_scope", "basket", "country", "lines_in_common_basket", "price_month_proxy",
          "requested_adjustment_month", "actual_adjustment_month", "adjustment_lag_months",
          "income_reference_year", "income_survey_year", "currency", "weekly_cost_local",
          "annualised_cost_local", "median_income_2024_local", "original_eur_income_burden_pct",
          "unadjusted_local_income_burden_pct", "hicp_2024_mean_index", "hicp_target_index",
          "hicp_source_flags", "inflation_factor", "cumulative_price_change_pct",
          "weekly_cost_2024_food_prices_local", "annual_cost_2024_food_prices_local",
          "weekly_cost_2024_food_prices_eur_at_collection_fx", "adjusted_income_burden_pct", "inflation_effect_pp",
          "currency_basis_effect_pp", "interpretation"]


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def validate_filters(data, filters):
    for key, value in filters.items():
        if data["dimension"][key]["category"]["index"] != {value: 0}:
            raise ValueError(f"Unexpected source filter {key}; expected {value}")


def hicp_factors(data, requested=REQUESTED_MONTH):
    validate_filters(data, {"freq": "M", "unit": "I25", "coicop18": "CP01"})
    if data["id"] != ["freq", "unit", "coicop18", "geo", "time"]:
        raise ValueError("Unexpected HICP dimension ordering")
    geos = data["dimension"]["geo"]["category"]["index"]
    times = data["dimension"]["time"]["category"]["index"]
    if set(geos) != {c.upper() for c in COUNTRIES} or data["size"] != [1, 1, 1, 4, len(times)]:
        raise ValueError("Unexpected HICP country or dimension selection")

    def observation(country, month):
        key = str(geos[country.upper()] * len(times) + times[month])
        value = data["value"].get(key)
        flag = data.get("status", {}).get(key, "")
        if value is None or value <= 0 or any(f in flag for f in ("e", "f", "p")):
            return None
        return float(value), flag

    months = sorted(t for t in times if f"{INCOME_REFERENCE_YEAR}-12" < t <= requested)
    common = [t for t in months if all(observation(c, t) is not None for c in COUNTRIES)]
    if not common:
        raise ValueError("No common non-estimated HICP target month; do not impute inflation")
    target = common[-1]
    factors = {}
    base_months = [f"{INCOME_REFERENCE_YEAR}-{m:02d}" for m in range(1, 13)]
    for c in COUNTRIES:
        if any(t not in times or observation(c, t) is None for t in base_months):
            raise ValueError(f"All twelve observed {INCOME_REFERENCE_YEAR} HICP months are required for {c}")
        base = math.fsum(observation(c, t)[0] for t in base_months) / 12
        end, end_flag = observation(c, target)
        flags = sorted({observation(c, t)[1] for t in base_months + [target]} - {""})
        factors[c] = dict(base=base, target=end, factor=end / base, flags=";".join(flags))
    return target, factors


def local_income(data):
    validate_filters(data, {"freq": "A", "age": "TOTAL", "sex": "T", "statinfo": "MED_EI",
                            "unit": "NAC", "geo": "RO", "time": str(INCOME_SURVEY_YEAR)})
    if data["size"] != [1] * 7 or set(data["value"]) != {"0"} or data["value"]["0"] <= 0:
        raise ValueError("Expected one valid Romanian national-currency income value")
    return dict(MEDIAN_INCOME, ro=float(data["value"]["0"]))


def calculate(lines, summaries, master, income, target, factors, quantities=None):
    quantities = WEEKLY_QTY if quantities is None else quantities
    cells = {(m["basket_item"], m["profile"], m["country"]): m for m in master}
    lag = (int(REQUESTED_MONTH[:4]) - int(target[:4])) * 12 + int(REQUESTED_MONTH[5:]) - int(target[5:])
    output = []
    for s in summaries:
        c, basket = s["country"], s["basket"]
        chosen = [r for r in lines if r["country"] == c and r["basket"] == basket and r["in_common_basket"] == "yes"]
        if not chosen or len(chosen) != int(s["lines_in_common_basket"]):
            raise ValueError("Empty basket or inconsistent summary; regenerate step 07")
        costs, euro_costs = [], []
        for r in chosen:
            qty, basis = quantities[r["basket_item"]]
            if qty != float(r["weekly_qty"]) or basis != r["qty_basis"]:
                raise ValueError("Quantity assumptions changed; regenerate step 07")
            m = cells[(r["basket_item"], r["profile"], c)]
            if m["comparable"] != "yes" or m["qty_basis"] != basis:
                raise ValueError("Invalid or stale included master product")
            if float(r["unit_price_eur"]) != float(m["unit_price_eur"]):
                raise ValueError("Master prices changed; regenerate step 07")
            euro_costs.append(float(m["unit_price_eur"]) * qty)
            if c == "ro":
                if m["currency"] != "RON" or not m["total_qty"] or float(m["total_qty"]) <= 0:
                    raise ValueError("Romanian basket requires original RON price and a valid quantity")
                # Original local prices: do not reconstruct RON from rounded euro outputs.
                unit_price = float(m["price_local"]) / float(m["total_qty"])
            else:
                if m["currency"] != "EUR":
                    raise ValueError("Expected euro-denominated source price")
                unit_price = float(m["unit_price_eur"])
            costs.append(unit_price * qty)
        annual = math.fsum(costs) * ANNUALISATION_WEEKS
        f = factors[c]
        adjusted_cost = annual / f["factor"]
        before, after = 100 * annual / income[c], 100 * adjusted_cost / income[c]
        original = 100 * math.fsum(euro_costs) * ANNUALISATION_WEEKS / MEDIAN_INCOME[c]
        if round(original, 2) != float(s["income_burden_pct"]):
            raise ValueError("Income assumptions or source prices changed; regenerate step 07")
        output.append(dict(comparison_scope=s["comparison_scope"], basket=basket, country=c,
                           lines_in_common_basket=len(chosen), price_month_proxy=REQUESTED_MONTH,
                           requested_adjustment_month=REQUESTED_MONTH, actual_adjustment_month=target,
                           adjustment_lag_months=lag, income_reference_year=INCOME_REFERENCE_YEAR,
                           income_survey_year=INCOME_SURVEY_YEAR, currency="RON" if c == "ro" else "EUR",
                           weekly_cost_local=round(annual / ANNUALISATION_WEEKS, 4), annualised_cost_local=round(annual, 4),
                           median_income_2024_local=income[c], original_eur_income_burden_pct=round(original, 4),
                           unadjusted_local_income_burden_pct=round(before, 4), hicp_2024_mean_index=round(f["base"], 8),
                           hicp_target_index=f["target"], hicp_source_flags=f["flags"], inflation_factor=round(f["factor"], 10),
                           cumulative_price_change_pct=round(100 * (f["factor"] - 1), 4),
                           weekly_cost_2024_food_prices_local=round(adjusted_cost / ANNUALISATION_WEEKS, 4),
                           annual_cost_2024_food_prices_local=round(adjusted_cost, 4),
                           weekly_cost_2024_food_prices_eur_at_collection_fx=round(math.fsum(euro_costs)/f["factor"],4),
                           adjusted_income_burden_pct=round(after, 4),
                           inflation_effect_pp=round(after - before, 4), currency_basis_effect_pp=round(before - original, 4),
                           interpretation="Estimated basket at 2024 food-price levels / observed 2024 income; national category approximation, not historical SKU prices or actual 2026 affordability"))
    return output


def plot(rows, path, target):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    counts = {r["lines_in_common_basket"] for r in rows}
    if len(counts) != 1:
        raise ValueError("Inflation comparison chart requires the same item count in both profiles")
    count = counts.pop()
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.3), sharey=True)
    series = [("unadjusted_local_income_burden_pct", "2026 cost / 2024 income", "#257de0"),
              ("adjusted_income_burden_pct", "2024 food-price cost / 2024 income", "#ef8b2c")]
    names = ["Spain", "France", "Italy", "Romania"]
    for ax, basket in zip(axes, ("economy", "brand")):
        for k, (key, label, colour) in enumerate(series):
            values = [next(r[key] for r in rows if r["basket"] == basket and r["country"] == c) for c in COUNTRIES]
            bars = ax.bar([i + (k - .5) * .32 for i in range(4)], values, .30, color=colour, label=label)
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width()/2, value + .12, f"{value:.1f}", ha="center", fontsize=6)
        ax.set_title(f"{basket.capitalize()} profile", loc="left", fontsize=10)
        ax.set_xticks(range(4), names, fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.2)
        ax.set_axisbelow(True)
        ax.margins(y=.2)
    axes[0].set_ylabel("Annualised basket cost / income benchmark (%)", fontsize=8)
    fig.suptitle("Basket income shares before and after food-price adjustment",
                 x=.5, y=.985, ha="center", fontsize=12, fontweight="bold")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center",
               bbox_to_anchor=(.5, .90), ncol=2, frameon=False, fontsize=8)
    fig.text(.02, .02, f"Same {count} items and quantities. Prices: November 2026 proxy. Income earned in 2024.\n"
             f"HICP: 2024 annual average to {target}; latest common non-estimated month. Food HICP deflates costs; observed 2024 income is unchanged. Not actual 2026 affordability.", fontsize=7)
    fig.tight_layout(rect=(0, .1, 1, .81))
    for extension in ("png", "pdf"):
        fig.savefig(path.with_suffix(f".{extension}"), dpi=200)
    plt.close(fig)


def main():
    hicp, ron = (json.loads(p.read_text(encoding="utf-8")) for p in (HICP_PATH, RON_PATH))
    target, factors = hicp_factors(hicp)
    income = local_income(ron)
    master = read_csv(DATA / "06_master_basket.csv")
    rows = []
    for prefix in ("07_basket", "07_same_items"):
        rows.extend(calculate(read_csv(DATA / f"{prefix}_lines.csv"), read_csv(DATA / f"{prefix}_summary.csv"),
                              master, income, target, factors))
    output = DATA / "08_inflation_benchmark.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest = dict(retrieved_date="2026-12-16", requested_month=REQUESTED_MONTH,
                    selected_month=target, base_period="2024 annual average of all twelve monthly indices",
                    selection="Latest month at or before requested month with positive observations for all four countries, excluding e/f/p flags; no interpolation or extrapolation",
                    index="Food and non-alcoholic beverages HICP, ECOICOP 2, 2025=100; single consistent series for base and target",
                    sources=[dict(file=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                                  dataset_updated=d.get("updated")) for p,d in ((HICP_PATH,hicp),(RON_PATH,ron))],
                    hicp_api_url="https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr?lang=EN&freq=M&coicop18=CP01&unit=I25&geo=ES&geo=FR&geo=IT&geo=RO&sinceTimePeriod=2024-01&untilTimePeriod=2026-11",
                    ron_income_api_url="https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ilc_di03?lang=EN&freq=A&statinfo=MED_EI&unit=NAC&age=TOTAL&sex=T&geo=RO&time=2025",
                    formula="factor = target HICP / mean(12 monthly HICP indices in 2024); 2024-food-price cost = observed local basket cost / factor; adjusted share = 100 * annualised deflated cost / observed 2024 local income",
                    limitations=["Any lag between the common HICP month and collection is recorded explicitly.",
                                 "National food/non-alcoholic beverage HICP approximates basket inflation; not the historical prices of selected products.",
                                 "Observed 2024 income remains unchanged; no estimate of actual 2026 affordability.",
                                 "Romanian affordability uses original RON costs and RON income; adjusted EUR costs use collection-date FX for display only."])
    (EXTERNAL / "inflation_provenance.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    shared = [r for r in rows if r["comparison_scope"] == "same_items_both_profiles_four_countries"]
    figures = ROOT / "report" / "figures"
    figures.mkdir(exist_ok=True)
    plot(shared, figures / "inflation_benchmark", target)
    print(f"HICP target: {target}; requested {REQUESTED_MONTH}. Outputs: {output}")
    for c in COUNTRIES:
        print(f"{c}: cumulative price change {100*(factors[c]['factor']-1):.2f}%")
        for r in shared:
            if r["country"] == c:
                print(f"  {r['basket']}: original EUR {r['original_eur_income_burden_pct']:.2f}%; "
                      f"local unadjusted {r['unadjusted_local_income_burden_pct']:.2f}%; food-adjusted share {r['adjusted_income_burden_pct']:.2f}%")


if __name__ == "__main__":
    main()
