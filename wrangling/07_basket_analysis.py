"""Step 7 - Basket cost, price index and affordability (RQ1 and RQ3).

Uses only the cells of the master dataset that are comparable (the Spanish seed
and its identical or equivalent matches, with a unit price). For each basket and line it takes ONE profile in
every country (see config: BRAND_DEFINED, FRESH_PRODUCE); a line enters the
common basket only if it is comparable in all four countries, so every country
is priced on exactly the same lines. Nothing is imputed.

  weekly cost   = sum over common lines of unit price x weekly quantity (config.WEEKLY_QTY)
  price index   = geometric mean over common lines of (unit price / geometric mean of
                  the 4 countries), x 100. Independent of the weekly quantities.
  income burden = weekly cost x 52 / median equivalised net income (config.MEDIAN_INCOME)

Input : data/06_master_basket.csv
Output: data/07_basket_lines.csv    one row per basket x line x country
        data/07_basket_summary.csv  coverage within each profile (15 vs 16 lines)
        data/07_same_items_lines.csv / 07_same_items_summary.csv
                                   intersection across both profiles and all countries
        data/07_profile_comparison.csv  direct profile differences on that intersection
        report/figures/basket_cost.pdf / .png  same-item comparison
Annual costs assume 52 identical weeks, not a forecast. Income ratios compare
November 2026 price proxies with 2024 income; no inflation adjustment is applied.
Run   : python wrangling/07_basket_analysis.py
"""
import argparse
import csv
import math
from collections import defaultdict

from config import (ANNUALISATION_WEEKS, BASKET, BRAND_DEFINED, DATA, FRESH_PRODUCE,
                    INCOME_COMPARISON_STATUS, INCOME_REFERENCE, INCOME_REFERENCE_YEAR,
                    INCOME_SOURCE_URL, INCOME_SURVEY_YEAR, MEDIAN_INCOME,
                    QUANTITY_SCENARIO, ROOT, WEEKLY_QTY)

COUNTRIES = ("es", "fr", "it", "ro")
NAMES = {"es": "Spain", "fr": "France", "it": "Italy", "ro": "Romania"}
BASKETS = ("economy", "brand")
LINE_FIELDS = ["basket", "basket_id", "basket_item", "profile", "country", "in_common_basket", "status",
               "match_label", "label_source", "product_name", "unit_price_eur", "qty_basis", "weekly_qty",
               "weekly_cost_eur"]
SUMMARY_FIELDS = ["basket", "country", "lines_comparable_here", "lines_in_common_basket", "weekly_cost_eur",
                  "annual_cost_eur", "price_index", "median_income_eur", "income_burden_pct", "income_reference",
                  "comparison_scope", "quantity_scenario", "annualisation_weeks", "annual_cost_interpretation",
                  "price_period", "income_survey_year", "income_reference_year", "income_comparison_status",
                  "income_source_url"]
COMPARISON_FIELDS = ["country", "lines_in_both_baskets", "economy_weekly_cost_eur", "brand_weekly_cost_eur",
                     "brand_extra_cost_eur", "brand_extra_cost_pct", "comparison_scope"]


def profile_for(basket, item):
    if basket == "economy":
        return "leading_brand" if item in BRAND_DEFINED else "private_label"
    return "private_label" if item in FRESH_PRODUCE else "leading_brand"


def analyse(master, common_items=None, quantities=None, quantity_scenario=QUANTITY_SCENARIO):
    quantities = WEEKLY_QTY if quantities is None else quantities
    cells = {(m["basket_item"], m["profile"], m["country"]): m for m in master}
    scope = "within_profile_four_countries" if common_items is None else "same_items_both_profiles_four_countries"
    lines, summary = [], []
    for basket in BASKETS:
        common, per_line = [], {}
        for rule in BASKET:
            item, profile = rule["item"], profile_for(basket, rule["item"])
            qty, basis = quantities[item]
            rows = {}
            for c in COUNTRIES:
                m = cells.get((item, profile, c), {})
                status = "ok"
                if m.get("comparable") != "yes":
                    status = f"not comparable ({m.get('match_label') or m.get('label_source') or 'missing'})"
                elif m["qty_basis"] != basis:
                    status = f"unit mismatch ({m['qty_basis']} vs {basis})"
                rows[c] = (m, status)
            ok = all(s == "ok" for _, s in rows.values()) and (common_items is None or item in common_items)
            if ok:
                common.append(item)
            per_line[item] = rows
            for c, (m, status) in rows.items():
                price = float(m["unit_price_eur"]) if status == "ok" else None
                lines.append(dict(basket=basket, basket_id=rule["id"], basket_item=item, profile=profile, country=c,
                                  in_common_basket="yes" if ok else "no", status=status,
                                  match_label=m.get("match_label", ""), label_source=m.get("label_source", ""),
                                  product_name=m.get("product_name", ""), unit_price_eur=price or "",
                                  qty_basis=basis, weekly_qty=qty,
                                  weekly_cost_eur=round(price * qty, 4) if price is not None else ""))
        # price index: geometric mean of the price relative to the 4-country geometric mean, per line
        log_rel = defaultdict(list)
        for item in common:
            logs = {c: math.log(float(per_line[item][c][0]["unit_price_eur"])) for c in COUNTRIES}
            centre = sum(logs.values()) / len(logs)
            for c in COUNTRIES:
                log_rel[c].append(logs[c] - centre)
        for c in COUNTRIES:
            cost = sum(float(per_line[i][c][0]["unit_price_eur"]) * quantities[i][0] for i in common)
            summary.append(dict(
                basket=basket, country=c,
                lines_comparable_here=sum(rows[c][1] == "ok" for rows in per_line.values()),
                lines_in_common_basket=len(common),
                weekly_cost_eur=round(cost, 2) if common else "",
                annual_cost_eur=round(cost * ANNUALISATION_WEEKS, 2) if common else "",
                price_index=round(100 * math.exp(sum(log_rel[c]) / len(log_rel[c])), 1) if common else "",
                median_income_eur=MEDIAN_INCOME[c],
                income_burden_pct=round(100 * cost * ANNUALISATION_WEEKS / MEDIAN_INCOME[c], 2) if common else "",
                income_reference=INCOME_REFERENCE, comparison_scope=scope,
                quantity_scenario=quantity_scenario, annualisation_weeks=ANNUALISATION_WEEKS,
                annual_cost_interpretation="52 identical weeks at observed prices; constant-price scenario, not forecast",
                price_period="2026-11 (git commit dates; exact scrape timestamps unavailable)",
                income_survey_year=INCOME_SURVEY_YEAR, income_reference_year=INCOME_REFERENCE_YEAR,
                income_comparison_status=INCOME_COMPARISON_STATUS, income_source_url=INCOME_SOURCE_URL))
    return lines, summary


def compare_profiles(lines):
    """Use the intersection of valid lines in BOTH baskets and ALL countries."""
    sets = {b: {r["basket_item"] for r in lines if r["basket"] == b and r["in_common_basket"] == "yes"}
            for b in BASKETS}
    return sets["economy"] & sets["brand"]


def profile_premiums(lines):
    output = []
    for country in COUNTRIES:
        rows = [r for r in lines if r["country"] == country and r["in_common_basket"] == "yes"]
        items = {b: {r["basket_item"] for r in rows if r["basket"] == b} for b in BASKETS}
        if items["economy"] != items["brand"]:
            raise ValueError("Profile premiums require exactly the same basket items")
        costs = {b: math.fsum(float(r["unit_price_eur"]) * r["weekly_qty"]
                            for r in rows if r["basket"] == b) for b in BASKETS}
        difference = costs["brand"] - costs["economy"]
        output.append(dict(country=country, lines_in_both_baskets=len(items["economy"]),
                           economy_weekly_cost_eur=round(costs["economy"], 2),
                           brand_weekly_cost_eur=round(costs["brand"], 2),
                           brand_extra_cost_eur=round(difference, 2) if items["economy"] else "",
                           brand_extra_cost_pct=round(100 * difference / costs["economy"], 2) if costs["economy"] else "",
                           comparison_scope="same_items_both_profiles_four_countries"))
    return output


def plot(summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"economy": "#257de0", "brand": "#f47230"}  # categorical slots 1-2 of the dataviz palette
    labels = {"economy": "Economy profile", "brand": "Brand profile"}
    plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#666666", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.3))
    for ax, key, title, fmt in ((axes[0], "weekly_cost_eur", "Weekly cost of the common basket (EUR)", "{:.2f}"),
                                (axes[1], "income_burden_pct", "Annualised cost / 2024 median income (%)", "{:.1f}%")):
        width = 0.38
        for k, basket in enumerate(BASKETS):
            values = [next(float(s[key]) for s in summary if s["basket"] == basket and s["country"] == c)
                      for c in COUNTRIES]
            xs = [i + (k - 0.5) * (width + 0.02) for i in range(len(COUNTRIES))]
            bars = ax.bar(xs, values, width, color=colors[basket], label=labels[basket], linewidth=0)
            for bar, v in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width() / 2, v, fmt.format(v), ha="center", va="bottom",
                        fontsize=6.5, color="#191919")
        n = {b: next(s["lines_in_common_basket"] for s in summary if s["basket"] == b) for b in BASKETS}
        ax.set_title(title, fontsize=8.5, loc="left", color="#191919")
        ax.set_xticks(range(len(COUNTRIES)), [NAMES[c] for c in COUNTRIES])
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e5e5", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.margins(y=0.12)
    handles, names = axes[0].get_legend_handles_labels()
    fig.suptitle("Basket costs and unadjusted income shares",
                 x=.5, y=.985, ha="center", fontsize=12, fontweight="bold")
    fig.legend(handles, names, frameon=False, fontsize=7, loc="upper center",
               bbox_to_anchor=(.5, .90), ncol=2)
    note = (f"Same {n['economy']} items and quantities in both profiles and all countries. Illustrative weekly basket.\n"
            "Prices: November 2026 proxy. Income: 2024 (EU-SILC 2025). Annualisation: 52 constant-price weeks; no inflation adjustment.")
    fig.text(0.01, 0.01, note, fontsize=6.5, color="#666666")
    fig.tight_layout(rect=(0, 0.09, 1, 0.82))
    for ext in ("pdf", "png"):
        fig.savefig(path.with_suffix(f".{ext}"), dpi=200)
    plt.close(fig)


def write(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Basket cost, price index and affordability.")
    parser.parse_args()
    with open(DATA / "06_master_basket.csv", encoding="utf-8-sig") as f:
        master = list(csv.DictReader(f))
    lines, summary = analyse(master)
    write(DATA / "07_basket_lines.csv", lines, LINE_FIELDS)
    write(DATA / "07_basket_summary.csv", summary, SUMMARY_FIELDS)
    shared = compare_profiles(lines)
    shared_lines, shared_summary = analyse(master, common_items=shared)
    write(DATA / "07_same_items_lines.csv", shared_lines, LINE_FIELDS)
    write(DATA / "07_same_items_summary.csv", shared_summary, SUMMARY_FIELDS)
    premiums = profile_premiums(shared_lines)
    write(DATA / "07_profile_comparison.csv", premiums, COMPARISON_FIELDS)

    for basket in BASKETS:
        rows = [s for s in summary if s["basket"] == basket]
        print(f"\n{basket} basket - {rows[0]['lines_in_common_basket']} of {len(BASKET)} lines comparable in all countries")
        dropped = sorted({l["basket_item"] for l in lines if l["basket"] == basket and l["in_common_basket"] == "no"})
        print("  not in common basket:", ", ".join(dropped) or "-")
        print(f"  {'':8}{'weekly':>9}{'annual':>10}{'index':>8}{'burden':>9}")
        for s in rows:
            if s["weekly_cost_eur"] != "":
                print(f"  {NAMES[s['country']]:8}{s['weekly_cost_eur']:>9.2f}{s['annual_cost_eur']:>10.2f}"
                      f"{s['price_index']:>8.1f}{s['income_burden_pct']:>8.2f}%")
    print(f"\nDirect economy / brand comparison: same {len(shared)} items in both profiles and all countries")
    for row in premiums:
        print(f"  {NAMES[row['country']]:8}: economy {row['economy_weekly_cost_eur']:.2f} EUR; "
              f"brand {row['brand_weekly_cost_eur']:.2f} EUR; difference {row['brand_extra_cost_eur']} EUR "
              f"({row['brand_extra_cost_pct']}%)")
    if all(s["weekly_cost_eur"] != "" for s in shared_summary):
        figures = ROOT / "report" / "figures"
        figures.mkdir(parents=True, exist_ok=True)
        plot(shared_summary, figures / "basket_cost")
        print(f"\nfigure -> {figures / 'basket_cost.pdf'}")
    else:
        print("\nNo common basket: figure not produced.")


if __name__ == "__main__":
    main()
