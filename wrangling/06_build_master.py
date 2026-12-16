"""Step 6 - Build the master dataset from the gold matches of the annotation.

Every basket item x profile is anchored on one Spanish SEED of the annotation
task (annotation/seeds.csv, main set). The first seed of each item whose role
maps to a profile is used:
  own_brand     -> private_label
  leading_brand -> leading_brand   (Coca-Cola and Nutella have two such seeds: the first one)
  own_brand_alt -> not used in the baskets (annotated only for agreement)

How one cell (basket item x profile x country) is filled:
  * es                      -> the seed itself (match_label = seed)
  * fr / it / ro            -> the product chosen in data/05_gold_matches.csv for
                               that seed and country, with its gold label
                               (identical / equivalent), or no product (unmatched)
A cell is comparable when it has a product, a unit price and the same quantity
basis (kg / l / unit) as the seed.

Input : data/05_gold_matches.csv, annotation/seeds.csv, data/02_basket_products.csv
Output: data/06_master_basket.csv   long table, one row per item x profile x country
        data/06_master_wide.csv     one row per item x profile, countries side by side
        data/06_master_issues.csv   errors (must be fixed) and warnings (to check)
Run   : python wrangling/06_build_master.py [--gold FILE] [--outdir DIR]
Exit code 1 when there are errors; the files are written anyway.
"""
import argparse
import csv
import sys
from evidence_review import enrich_products, load_review
from collections import Counter, defaultdict
from pathlib import Path

from config import DATA, ROOT

COUNTRIES = ("es", "fr", "it", "ro")
TARGETS = COUNTRIES[1:]
LABELS = ("seed", "identical", "equivalent", "unmatched")
ROLE_PROFILE = {"own_brand": "private_label", "leading_brand": "leading_brand"}
MASTER = ["basket_id", "basket_item", "profile", "country", "seed_role", "seed_row_id", "unit", "match_label",
          "label_source", "confidence", "comparable", "notes", "product_name", "brand", "ean", "ean_status",
          "same_ean_in", "total_qty", "qty_basis", "price_local", "currency", "fx_rate", "fx_date", "price_eur",
          "unit_price_eur", "unit_price_displayed_eur", "promo_flag", "promo_label", "size_flags",
          "unit_price_outlier", "assignment_flag", "store", "collected_date", "url", "row_id", "source_file"]
FROM_PRODUCT = ["ean", "ean_status", "total_qty", "qty_basis", "price_local", "currency", "fx_rate", "fx_date",
                "price_eur", "unit_price_eur", "unit_price_displayed_eur", "promo_flag", "promo_label",
                "size_flags", "unit_price_outlier", "assignment_flag", "store", "collected_date", "url",
                "row_id", "source_file"]
ISSUES = ["level", "basket_item", "profile", "country", "unit", "issue"]


def read_csv(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def anchor_seeds(seeds):
    """{(basket_item, profile): seed row} using the first main seed whose role maps to the profile."""
    anchors = {}
    for s in seeds:
        profile = ROLE_PROFILE.get(s["seed_role"])
        if s["set"] == "main" and profile:
            anchors.setdefault((s["basket_item"], profile), s)
    return anchors


def build(anchors, gold, products):
    issues = []

    def report(level, cell, text):
        issues.append(dict(level=level, basket_item=cell["basket_item"], profile=cell["profile"],
                           country=cell["country"], unit=cell["unit"], issue=text))

    by_seed = {(g["seed_row_id"], g["seed_role"], g["target_country"]): g for g in gold}
    master = []
    for (item, profile), seed in anchors.items():
        base = dict.fromkeys(MASTER, "")
        base.update(basket_id=seed["basket_id"], basket_item=item, profile=profile, seed_role=seed["seed_role"],
                    seed_row_id=seed["row_id"])
        cells = [dict(base, country="es", match_label="seed", label_source="seed", row_id=seed["row_id"])]
        for country in TARGETS:
            g = by_seed.get((seed["row_id"], seed["seed_role"], country))
            cell = dict(base, country=country)
            if g is None:
                report("error", cell, f"no gold match for seed {seed['row_id']} in {country}")
                cell.update(label_source="error")
            else:
                cell.update(unit=g["unit"], match_label=g["label"], label_source=g["source"],
                            confidence=g["confidence"], notes=g["note"], row_id=g["match_row_id"])
                if g["label"] not in LABELS[1:]:
                    report("error", cell, f"gold label '{g['label']}' is not identical/equivalent/unmatched")
                    cell.update(label_source="error")
            cells.append(cell)
        for cell in cells:
            if not cell["row_id"]:
                if cell["match_label"] in ("identical", "equivalent"):
                    report("error", cell, f"{cell['match_label']} without a matched product")
                    cell["label_source"] = "error"
                continue
            record = products.get(cell["row_id"])
            if record is None:
                report("error", cell, f"row_id {cell['row_id']} not found in data/02_basket_products.csv: "
                                      "the gold matches are stale (step 2 was re-run after the annotation)")
                cell.update(label_source="error")
                continue
            cell.update({k: record[k] for k in FROM_PRODUCT})
            cell.update(product_name=record["name_raw"], brand=record["brand_raw"])
        check(cells, report)
        master.extend(cells)
    return master, issues


def check(cells, report):
    """Checks inside one basket item x profile against its seed, and the comparable flag."""
    seed = cells[0]
    for c in cells:
        same = [o for o in cells if o is not c and c["ean_status"] == "valid_gtin" and o["ean"] == c["ean"]]
        c["same_ean_in"] = ", ".join(sorted(o["country"].upper() for o in same))
        if c["match_label"] == "identical" and c["ean"] != seed["ean"]:
            report("error", c, "identical, but the barcode differs from the seed")
            c["label_source"] = "error"
        if c["match_label"] in LABELS[:3] and c["row_id"] and not c["unit_price_eur"]:
            report("warning", c, "no unit price: kept, but not comparable")
        if c["qty_basis"] and seed["qty_basis"] and c["qty_basis"] != seed["qty_basis"]:
            report("warning", c, f"quantity basis {c['qty_basis']} differs from the seed ({seed['qty_basis']})")
        c["comparable"] = "yes" if (c["match_label"] in LABELS[:3] and c["unit_price_eur"]
                                    and c["qty_basis"] == seed["qty_basis"] and c["label_source"] != "error") else "no"


def wide(master):
    groups = defaultdict(dict)
    for m in master:
        groups[(int(m["basket_id"]), m["basket_item"], m["profile"])][m["country"]] = m
    rows = []
    for (bid, item, profile), per in sorted(groups.items(), key=lambda g: (g[0][0], g[0][2] != "private_label")):
        comparable = [c for c in COUNTRIES if per.get(c, {}).get("comparable") == "yes"]
        row = dict(basket_id=bid, basket_item=item, profile=profile,
                   unit=next((f"EUR/{per[c]['qty_basis']}" for c in comparable), ""),
                   n_comparable=len(comparable), countries_comparable=",".join(comparable))
        for c in COUNTRIES:
            m = per.get(c, {})
            row.update({f"{c}_label": m.get("match_label", ""), f"{c}_source": m.get("label_source", ""),
                        f"{c}_unit_price_eur": m.get("unit_price_eur", ""), f"{c}_product": m.get("product_name", "")})
        rows.append(row)
    return rows


def write(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Build the master dataset from the gold matches.")
    parser.add_argument("--gold", type=Path, default=DATA / "05_gold_matches.csv")
    parser.add_argument("--outdir", type=Path, default=DATA)
    args = parser.parse_args()

    if not args.gold.exists():
        sys.exit(f"{args.gold} does not exist: run python wrangling/05_agreement.py --gold first.")
    anchors = anchor_seeds(read_csv(ROOT / "annotation" / "seeds.csv"))
    products = {r["row_id"]: r for r in read_csv(DATA / "02_basket_products.csv")}
    enrich_products(products, load_review())
    master, issues = build(anchors, read_csv(args.gold), products)
    master.sort(key=lambda m: (int(m["basket_id"]), m["profile"] != "private_label", COUNTRIES.index(m["country"])))

    args.outdir.mkdir(parents=True, exist_ok=True)
    wide_rows = wide(master)
    write(args.outdir / "06_master_basket.csv", master, MASTER)
    write(args.outdir / "06_master_wide.csv", wide_rows, list(wide_rows[0].keys()))
    write(args.outdir / "06_master_issues.csv", issues, ISSUES)

    print(f"{len(master)} cells (basket item x profile x country) from {len(anchors)} seeds - "
          f"label_source: {dict(Counter(m['label_source'] for m in master))}")
    print(f"{'':12}" + "".join(f"{c:>8}" for c in COUNTRIES))
    for label in LABELS:
        counts = [sum(m["country"] == c and m["match_label"] == label for m in master) for c in COUNTRIES]
        print(f"{label:12}" + "".join(f"{n:>8}" for n in counts))
    counts = Counter(r["n_comparable"] for r in wide_rows)
    print("groups comparable in 4 / 3 / 2 countries:", counts[4], "/", counts[3], "/", counts[2],
          f"(of {len(wide_rows)})")
    level = Counter(i["level"] for i in issues)
    print(f"issues: {level['error']} errors, {level['warning']} warnings -> 06_master_issues.csv")
    print(f"-> {args.outdir}")
    if level["error"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
