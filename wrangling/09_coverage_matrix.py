"""Visualise price-comparison coverage, not national product availability.

Run after steps 06 and 07: python3 wrangling/09_coverage_matrix.py
The chart uses categorical colour plus letters, as in the visualisation lectures.
It does not change any matching decision, price or basket calculation.
"""
import csv
import math
from collections import Counter

from config import BASKET, DATA, ROOT

COUNTRIES = ("es", "fr", "it", "ro")
NAMES = dict(es="Spain", fr="France", it="Italy", ro="Romania")
STATES = ("comparable", "no_accepted_match", "price_or_basis_gap")
LETTERS = dict(zip(STATES, ("C", "N", "P")))
COLOURS = ("#4477AA", "#E6E6E6", "#EECC66")
LABELS = {
    "spaghetti": "Spaghetti", "rice": "Rice", "olive_oil": "Extra virgin olive oil",
    "wheat_flour": "Wheat flour", "white_sugar": "White sugar", "ground_coffee": "Ground coffee",
    "crushed_tomato": "Crushed tomato", "tuna_in_oil": "Tuna in olive oil", "whole_milk": "Whole milk",
    "plain_yogurt": "Plain yogurt", "butter": "Unsalted butter", "corn_flakes": "Corn flakes",
    "mineral_water": "Still water", "chicken_breast": "Chicken breast", "tomato": "Fresh tomatoes",
    "potato": "Potatoes", "apple": "Apples", "banana": "Bananas", "eggs": "Eggs",
    "sliced_bread": "Sliced bread", "coca_cola": "Coca-Cola", "nutella": "Nutella",
}
FIELDS = ["basket", "basket_id", "basket_item", "country", "profile", "coverage_status", "cell_label",
          "in_profile_common_basket", "match_label", "label_source", "product_row_id", "product_name",
          "expected_basis", "recorded_basis", "unit_price_eur", "reason", "decision_note"]
SUMMARY_FIELDS = ["basket", "country", "total_items", "comparable", "no_accepted_match", "price_or_basis_gap",
                  "common_in_four_countries", "same_items_both_profiles"]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def classify(product, expected_basis):
    if product.get("label_source") == "error":
        raise ValueError("Resolve master validation errors before visualising coverage")
    label = product.get("match_label")
    if label == "unmatched":
        if product.get("row_id"):
            raise ValueError("Unmatched product must not have a selected row")
        return "no_accepted_match", "No accepted equivalent or identical candidate for this reference product"
    if label not in ("seed", "identical", "equivalent") or not product.get("row_id"):
        raise ValueError("Missing or inconsistent final matching decision")
    if not product.get("unit_price_eur"):
        return "price_or_basis_gap", "Accepted product; historical unit price is missing or unverified"
    price = float(product["unit_price_eur"])
    if not math.isfinite(price) or price <= 0:
        raise ValueError("Invalid unit price; resolve it before drawing coverage")
    if product.get("qty_basis") != expected_basis:
        return "price_or_basis_gap", "Accepted product; recorded quantity basis is incompatible with the basket"
    if product.get("comparable") != "yes":
        raise ValueError("Master comparability disagrees with product and price fields")
    return "comparable", "Reference seed or accepted match with a usable unit price on the required basis"


def build(lines, master):
    cells = {(p["basket_item"], p["profile"], p["country"]): p for p in master}
    if len(cells) != len(master):
        raise ValueError("Duplicate master cells")
    expected = {(b, rule["item"], c) for b in ("economy", "brand") for rule in BASKET for c in COUNTRIES}
    if len(lines) != len(expected) or {(r["basket"], r["basket_item"], r["country"]) for r in lines} != expected:
        raise ValueError("Expected one row for every basket, item and country; rerun step 07")
    output = []
    for r in lines:
        p = cells[(r["basket_item"], r["profile"], r["country"])]
        status, reason = classify(p, r["qty_basis"])
        if (status == "comparable") != (r["status"] == "ok"):
            raise ValueError("Step-07 and master comparability differ; regenerate step 07")
        if status == "comparable" and float(r["unit_price_eur"]) != float(p["unit_price_eur"]):
            raise ValueError("Step-07 prices are stale")
        output.append(dict(basket=r["basket"], basket_id=r["basket_id"], basket_item=r["basket_item"],
                           country=r["country"], profile=r["profile"], coverage_status=status,
                           cell_label=LETTERS[status], in_profile_common_basket=r["in_common_basket"],
                           match_label=p["match_label"], label_source=p["label_source"], product_row_id=p["row_id"],
                           product_name=p["product_name"], expected_basis=r["qty_basis"], recorded_basis=p["qty_basis"],
                           unit_price_eur=p["unit_price_eur"], reason=reason, decision_note=p.get("notes", "")))
    common = {}
    for b in ("economy", "brand"):
        common[b] = set()
        for rule in BASKET:
            rows = [r for r in output if r["basket"] == b and r["basket_item"] == rule["item"]]
            accepted = all(r["coverage_status"] == "comparable" for r in rows)
            if any((r["in_profile_common_basket"] == "yes") != accepted for r in rows):
                raise ValueError("Common-basket flag differs from all-country coverage")
            if accepted:
                common[b].add(rule["item"])
    shared = len(common["economy"] & common["brand"])
    summary = []
    for b in ("economy", "brand"):
        for c in COUNTRIES:
            counts = Counter(r["coverage_status"] for r in output if r["basket"] == b and r["country"] == c)
            summary.append(dict(basket=b, country=c, total_items=len(BASKET),
                                **{s: counts[s] for s in STATES},
                                common_in_four_countries=len(common[b]), same_items_both_profiles=shared))
    return output, summary


def plot(rows, summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 9.1))
    codes = {s: i for i,s in enumerate(STATES)}
    for ax, basket in zip(axes, ("economy", "brand")):
        per = {(r["basket_item"], r["country"]): r for r in rows if r["basket"] == basket}
        grid = [[codes[per[rule["item"], c]["coverage_status"]] for c in COUNTRIES] for rule in BASKET]
        ax.imshow(grid, cmap=ListedColormap(COLOURS), vmin=-.5, vmax=2.5, aspect="auto", interpolation="nearest")
        n = next(r["common_in_four_countries"] for r in summary if r["basket"] == basket)
        ax.set_title(f"{basket.capitalize()} profile\n{n}/{len(BASKET)} common items (all countries)",
                     fontsize=10.5, loc="left", pad=15)
        ax.set_yticks(range(len(BASKET)), [LABELS[r["item"]] for r in BASKET], fontsize=10)
        totals = {r["country"]:r["comparable"] for r in summary if r["basket"] == basket}
        ax.set_xticks(range(4), [f"{NAMES[c]}\n{totals[c]}/{len(BASKET)}" for c in COUNTRIES], fontsize=9)
        ax.xaxis.tick_top()
        ax.tick_params(axis="both", which="both", length=0, pad=7)
        ax.set_xticks([i-.5 for i in range(5)], minor=True)
        ax.set_yticks([i-.5 for i in range(len(BASKET)+1)], minor=True)
        ax.grid(which="minor", color="white", linewidth=1.5)
        for spine in ax.spines.values():
            spine.set_visible(False)
        for i,rule in enumerate(BASKET):
            for j,c in enumerate(COUNTRIES):
                state = per[rule["item"], c]["coverage_status"]
                ax.text(j, i, LETTERS[state], ha="center", va="center", fontsize=10,
                        color="white" if state == "comparable" else "#222222", fontweight="bold")
    fig.suptitle("Which basket items have a comparable product and price?", fontsize=15, x=.5, ha="center", fontweight="bold", y=.985)
    legends = ["C  Comparable product and unit price", "N  No accepted match in collected candidates",
               "P  Accepted match; usable price or basis missing"]
    fig.legend([Patch(facecolor=c) for c in COLOURS], legends, loc="lower left", bbox_to_anchor=(.015,.043),
               frameon=False, ncol=1, fontsize=9, handlelength=1.3, labelspacing=.5)
    fig.text(.02,.012,"Country counts show comparable items, not the size of the raw catalogue. Spain supplies the reference products.\n"
             "A row enters a profile's common basket only when all four cells are C. N and P do not establish national unavailability.",
             fontsize=8.5, color="#444444")
    fig.tight_layout(rect=(0,.135,1,.94), w_pad=3)
    for ext in ("pdf", "png"):
        fig.savefig(path.with_suffix(f".{ext}"), dpi=220)
    plt.close(fig)


def write(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows, summary = build(read(DATA/"07_basket_lines.csv"), read(DATA/"06_master_basket.csv"))
    write(DATA/"09_coverage_matrix.csv", rows, FIELDS)
    write(DATA/"09_coverage_summary.csv", summary, SUMMARY_FIELDS)
    figures = ROOT/"report"/"figures"
    figures.mkdir(exist_ok=True)
    plot(rows, summary, figures/"coverage_matrix")
    for basket in ("economy", "brand"):
        part = [r for r in summary if r["basket"] == basket]
        print(f"{basket}: {part[0]['common_in_four_countries']}/22 common items; "
              + ", ".join(f"{r['country']} {r['comparable']}/22 comparable" for r in part))
    print("-> data/09_coverage_matrix.csv, data/09_coverage_summary.csv, report/figures/coverage_matrix.pdf/.png")


if __name__ == "__main__":
    main()
