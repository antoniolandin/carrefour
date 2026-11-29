"""Step 5 - Basket cost, price index and affordability (RQ1 and RQ3).

Uses only the cells of the master dataset that are comparable (identical or
equivalent, with a unit price). For each basket and line it takes ONE profile in
every country (see config: BRAND_DEFINED, FRESH_PRODUCE); a line enters the
common basket only if it is comparable in all four countries, so every country
is priced on exactly the same lines. Nothing is imputed.

  weekly cost   = sum over common lines of unit price x weekly quantity (config.WEEKLY_QTY)
  price index   = geometric mean over common lines of (unit price / geometric mean of
                  the 4 countries), x 100. Independent of the weekly quantities.
  income burden = weekly cost x 52 / median equivalised net income (config.MEDIAN_INCOME)

Input : data/04_master_basket[_provisional].csv
Output: data/05_basket_lines[_provisional].csv    one row per basket x line x country
        data/05_basket_summary[_provisional].csv  one row per basket x country
        report/figures/basket_cost[_provisional].pdf / .png
Run   : python wrangling/05_basket_analysis.py [--provisional]
"""
import argparse
import csv
import math
from collections import defaultdict

from config import (BASKET, BRAND_DEFINED, DATA, FRESH_PRODUCE, INCOME_REFERENCE, MEDIAN_INCOME, ROOT,
                    WEEKLY_QTY)

COUNTRIES = ("es", "fr", "it", "ro")
NAMES = {"es": "Spain", "fr": "France", "it": "Italy", "ro": "Romania"}
BASKETS = ("economy", "brand")
LINE_FIELDS = ["basket", "basket_id", "basket_item", "profile", "country", "in_common_basket", "status",
               "match_label", "label_source", "product_name", "unit_price_eur", "qty_basis", "weekly_qty",
               "weekly_cost_eur"]
SUMMARY_FIELDS = ["basket", "country", "lines_comparable_here", "lines_in_common_basket", "weekly_cost_eur",
                  "annual_cost_eur", "price_index", "median_income_eur", "income_burden_pct", "income_reference",
                  "provisional_cells_used"]


def profile_for(basket, item):
    if basket == "economy":
        return "leading_brand" if item in BRAND_DEFINED else "private_label"
    return "private_label" if item in FRESH_PRODUCE else "leading_brand"


def analyse(master):
    cells = {(m["basket_item"], m["profile"], m["country"]): m for m in master}
    lines, summary = [], []
    for basket in BASKETS:
        common, per_line = [], {}
        for rule in BASKET:
            item, profile = rule["item"], profile_for(basket, rule["item"])
            qty, basis = WEEKLY_QTY[item]
            rows = {}
            for c in COUNTRIES:
                m = cells.get((item, profile, c), {})
                status = "ok"
                if m.get("comparable") != "yes":
                    status = f"not comparable ({m.get('match_label') or m.get('label_source') or 'missing'})"
                elif m["qty_basis"] != basis:
                    status = f"unit mismatch ({m['qty_basis']} vs {basis})"
                rows[c] = (m, status)
            ok = all(s == "ok" for _, s in rows.values())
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
            cost = sum(float(per_line[i][c][0]["unit_price_eur"]) * WEEKLY_QTY[i][0] for i in common)
            provisional = sum(per_line[i][c][0]["label_source"] == "suggestion_not_reviewed" for i in common)
            summary.append(dict(
                basket=basket, country=c,
                lines_comparable_here=sum(rows[c][1] == "ok" for rows in per_line.values()),
                lines_in_common_basket=len(common),
                weekly_cost_eur=round(cost, 2) if common else "",
                annual_cost_eur=round(cost * 52, 2) if common else "",
                price_index=round(100 * math.exp(sum(log_rel[c]) / len(log_rel[c])), 1) if common else "",
                median_income_eur=MEDIAN_INCOME[c],
                income_burden_pct=round(100 * cost * 52 / MEDIAN_INCOME[c], 2) if common else "",
                income_reference=INCOME_REFERENCE, provisional_cells_used=provisional))
    return lines, summary


def plot(summary, path, provisional):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"economy": "#257de0", "brand": "#f47230"}  # categorical slots 1-2 of the dataviz palette
    labels = {"economy": "Economy basket (own brand)", "brand": "Brand basket (leading brand)"}
    plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#666666", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.9))
    for ax, key, title, fmt in ((axes[0], "weekly_cost_eur", "Weekly cost of the common basket (EUR)", "{:.2f}"),
                                (axes[1], "income_burden_pct", "Annual cost as % of median income", "{:.1f}%")):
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
    fig.legend(handles, names, frameon=False, fontsize=7, loc="upper center", ncol=2)
    note = f"Common basket: {n['economy']} lines (economy), {n['brand']} lines (brand)."
    if provisional:
        note += "  PROVISIONAL: unreviewed matches."
    fig.text(0.01, 0.01, note, fontsize=6.5, color="#666666")
    fig.tight_layout(rect=(0, 0.04, 1, 0.92))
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
    parser.add_argument("--provisional", action="store_true", help="use 04_master_basket_provisional.csv")
    args = parser.parse_args()
    suffix = "_provisional" if args.provisional else ""
    with open(DATA / f"04_master_basket{suffix}.csv", encoding="utf-8-sig") as f:
        master = list(csv.DictReader(f))
    lines, summary = analyse(master)
    write(DATA / f"05_basket_lines{suffix}.csv", lines, LINE_FIELDS)
    write(DATA / f"05_basket_summary{suffix}.csv", summary, SUMMARY_FIELDS)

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
    if all(s["weekly_cost_eur"] != "" for s in summary):
        figures = ROOT / "report" / "figures"
        figures.mkdir(parents=True, exist_ok=True)
        plot(summary, figures / f"basket_cost{suffix}", args.provisional)
        print(f"\nfigure -> {figures / f'basket_cost{suffix}.pdf'}")
    else:
        print("\nNo common basket yet (review pending): figure not produced.")
    if args.provisional:
        print("PROVISIONAL: built on unreviewed suggestions. Do not report these numbers as final.")


if __name__ == "__main__":
    main()
