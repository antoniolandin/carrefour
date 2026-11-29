"""Step 4 - Build the master dataset from the manual review.

Reads the reviewer's decisions in data/03_review_matches.xlsx (sheet 'review',
columns final_choice / final_label / final_confidence / reviewer_notes), joins
each chosen product with its full record from data/02_basket_products.csv and
writes one row per basket item x profile x country.

How one cell (basket item x profile x country) is read:
  * one row with an x in final_choice  -> that product, with its final_label
  * no x, final_label = unmatched      -> unmatched, no product
  * no candidate at all                -> unmatched (label_source = no_candidate)
  * nothing marked                     -> pending (or the suggestion, with --provisional)
Suggestions are never promoted silently: with --provisional they keep
label_source = suggestion_not_reviewed and every output file gets the suffix
_provisional, so a draft can never overwrite or be mistaken for the final data.

Input : data/03_review_matches.xlsx, data/02_basket_products.csv
Output: data/04_master_basket.csv   long table, one row per item x profile x country
        data/04_master_wide.csv     one row per item x profile, countries side by side
        data/04_review_issues.csv   errors (must be fixed) and warnings (to check)
Run   : python wrangling/04_build_master.py [--provisional] [--review FILE] [--outdir DIR]
Exit code 1 when the review contains errors; the files are written anyway.
"""
import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from config import DATA

COUNTRIES = ("es", "fr", "it", "ro")
LABELS = ("identical", "equivalent", "unmatched")
CONFIDENCE = ("high", "medium", "low")
MASTER = ["basket_id", "basket_item", "profile", "country", "match_label", "label_source", "confidence",
          "comparable", "candidate_rank", "reviewer_notes", "product_name", "brand", "ean", "ean_status",
          "same_ean_in", "pack", "total_qty", "qty_basis", "price_local", "currency", "fx_rate", "fx_date",
          "price_eur", "unit_price_eur", "unit_price_displayed_eur", "promo_flag", "promo_label", "size_flags",
          "unit_price_outlier", "assignment_flag", "store", "collected_date", "url", "row_id", "source_file",
          "pipeline_note"]
FROM_PRODUCT = ["ean", "ean_status", "total_qty", "qty_basis", "price_local", "currency", "fx_rate", "fx_date",
                "price_eur", "unit_price_eur", "unit_price_displayed_eur", "promo_flag", "promo_label",
                "size_flags", "unit_price_outlier", "assignment_flag", "store", "collected_date", "url",
                "row_id", "source_file"]
ISSUES = ["level", "basket_item", "profile", "country", "excel_row", "issue"]


def read_review(path):
    sheet = load_workbook(path, read_only=True, data_only=True)["review"]
    rows = sheet.iter_rows(values_only=True)
    header = ["" if h is None else str(h) for h in next(rows)]
    review = []
    for number, values in enumerate(rows, start=2):
        row = {h: "" if v is None else str(v).strip() for h, v in zip(header, values)}
        if not row.get("group_id"):
            continue
        for col in ("final_choice", "final_label", "final_confidence"):
            row[col] = row.get(col, "").lower()
        row["excel_row"] = number
        review.append(row)
    return review


def rank(row):
    return int(float(row["rank"])) if row["rank"] else 99


def decide(rows, provisional, report):
    """Return (chosen row or None, label, label_source, confidence) for one cell."""
    for r in rows:
        if r["final_label"] and r["final_label"] not in LABELS:
            report("error", r, f"final_label '{r['final_label']}' is not one of: {', '.join(LABELS)}")
        if r["final_confidence"] and r["final_confidence"] not in CONFIDENCE:
            report("error", r, f"final_confidence '{r['final_confidence']}' is not one of: {', '.join(CONFIDENCE)}")
    chosen = [r for r in rows if r["final_choice"]]
    if len(chosen) > 1:
        report("error", chosen[1], f"{len(chosen)} products have final_choice marked; keep only one")
        return None, "", "error", ""
    if chosen:
        row = chosen[0]
        if row["role"] == "no_candidate":
            report("error", row, "final_choice marked on a row that has no product")
            return None, "", "error", ""
        if row["final_label"] not in LABELS:
            report("error", row, "the chosen product has no valid final_label")
            return None, "", "error", row["final_confidence"]
        for r in rows:
            if r is not row and r["final_label"]:
                report("warning", r, "final_label on a row that is not the chosen one: ignored")
        if not row["final_confidence"]:
            report("warning", row, "final_confidence is empty")
        return row, row["final_label"], "reviewed", row["final_confidence"]
    labelled = [r for r in rows if r["final_label"] in LABELS]
    if labelled:
        if all(r["final_label"] == "unmatched" for r in labelled):
            return None, "unmatched", "reviewed", next((r["final_confidence"] for r in labelled if r["final_confidence"]), "")
        report("error", labelled[0], f"'{labelled[0]['final_label']}' without an x in final_choice: which product?")
        return None, "", "error", ""
    if rows[0]["role"] == "no_candidate":
        return None, "unmatched", "no_candidate", "high"
    if provisional:
        top = min(rows, key=rank)
        return top, top["suggested_label"], "suggestion_not_reviewed", top["suggested_confidence"]
    return None, "", "pending", ""


def build(review, products, provisional):
    issues = []
    cells = defaultdict(list)
    for r in review:
        cells[(r["group_id"], r["country"])].append(r)
    master = []
    for (_, country), rows in cells.items():
        first = rows[0]

        def report(level, row, text, first=first):
            issues.append(dict(level=level, basket_item=first["basket_item"], profile=first["profile"],
                               country=first["country"], excel_row=row["excel_row"] if row else "", issue=text))

        row, label, source, confidence = decide(rows, provisional, report)
        shown = row or min(rows, key=rank)
        note = " | ".join(dict.fromkeys(n for n in (shown["candidate_note"], shown["suggestion_reason"]) if n))
        out = dict.fromkeys(MASTER, "")
        out.update(basket_id=first["basket_id"], basket_item=first["basket_item"], profile=first["profile"],
                   country=country, match_label=label, label_source=source, confidence=confidence,
                   reviewer_notes=" | ".join(r["reviewer_notes"] for r in rows if r["reviewer_notes"]),
                   pipeline_note=note)
        if row is not None:
            record = products.get(row["row_id"])
            if record is None or record["name_raw"].strip() != row["name_raw"]:
                report("error", row, f"row_id {row['row_id']} no longer matches data/02_basket_products.csv: "
                                     "the review is stale (step 2 was re-run after generating it)")
                out.update(match_label="", label_source="error")
            else:
                out.update({k: record[k] for k in FROM_PRODUCT})
                out.update(product_name=record["name_raw"], brand=row["brand"], pack=row["pack"],
                           candidate_rank=row["rank"])
        out["_excel_row"] = row["excel_row"] if row else ""
        master.append(out)
    check_groups(master, issues)
    for m in master:
        m.pop("_excel_row")
    return master, issues


def check_groups(master, issues):
    """Cross-country checks inside each basket item x profile, and the comparable flag."""
    def report(level, m, text):
        issues.append(dict(level=level, basket_item=m["basket_item"], profile=m["profile"],
                           country=m["country"], excel_row=m["_excel_row"], issue=text))

    groups = defaultdict(list)
    for m in master:
        groups[(m["basket_item"], m["profile"])].append(m)
    for rows in groups.values():
        for m in rows:
            same = [o for o in rows if o is not m and m["ean_status"] == "valid_gtin" and o["ean"] == m["ean"]]
            m["same_ean_in"] = ", ".join(sorted(o["country"].upper() for o in same))
            if m["match_label"] == "identical":
                if m["ean_status"] != "valid_gtin":
                    report("error", m, "identical requires a valid barcode"
                                       + (" (Romania has none: use equivalent)" if m["country"] == "ro" else ""))
                    m["label_source"] = "error"
                elif not same:
                    report("warning", m, "identical, but no other country in this group selected the same barcode")
                else:
                    if any(o["match_label"] != "identical" for o in same):
                        report("warning", m, "same barcode labelled differently in "
                               + ", ".join(o["country"].upper() for o in same if o["match_label"] != "identical"))
                    qty = float(m["total_qty"] or 0)
                    if any(qty and o["total_qty"] and abs(float(o["total_qty"]) - qty) / qty > 0.05 for o in same):
                        report("warning", m, "identical, but the pack size differs from the same barcode in another country")
            if m["match_label"] in ("identical", "equivalent") and not m["unit_price_eur"]:
                report("warning", m, "no unit price: kept, but not comparable")
            m["comparable"] = "yes" if (m["match_label"] in ("identical", "equivalent") and m["unit_price_eur"]
                                        and m["label_source"] != "error") else "no"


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
    parser = argparse.ArgumentParser(description="Build the master dataset from the manual review.")
    parser.add_argument("--provisional", action="store_true",
                        help="fill unreviewed cells with the suggestion (marked suggestion_not_reviewed)")
    parser.add_argument("--review", type=Path, default=DATA / "03_review_matches.xlsx")
    parser.add_argument("--outdir", type=Path, default=DATA)
    args = parser.parse_args()

    review = read_review(args.review)
    with open(DATA / "02_basket_products.csv", encoding="utf-8-sig") as f:
        products = {r["row_id"]: r for r in csv.DictReader(f)}
    master, issues = build(review, products, args.provisional)
    master.sort(key=lambda m: (int(m["basket_id"]), m["profile"] != "private_label", COUNTRIES.index(m["country"])))

    suffix = "_provisional" if args.provisional else ""
    args.outdir.mkdir(parents=True, exist_ok=True)
    wide_rows = wide(master)
    write(args.outdir / f"04_master_basket{suffix}.csv", master, MASTER)
    write(args.outdir / f"04_master_wide{suffix}.csv", wide_rows, list(wide_rows[0].keys()))
    write(args.outdir / f"04_review_issues{suffix}.csv", issues, ISSUES)

    sources = Counter(m["label_source"] for m in master)
    print(f"{len(master)} cells (basket item x profile x country) - label_source: {dict(sources)}")
    print(f"{'':12}" + "".join(f"{c:>8}" for c in COUNTRIES))
    for label in LABELS + ("",):
        counts = [sum(m["country"] == c and m["match_label"] == label for m in master) for c in COUNTRIES]
        print(f"{label or '(pending)':12}" + "".join(f"{n:>8}" for n in counts))
    counts = Counter(r["n_comparable"] for r in wide_rows)
    print("groups comparable in 4 / 3 / 2 countries:", counts[4], "/", counts[3], "/", counts[2],
          f"(of {len(wide_rows)})")
    level = Counter(i["level"] for i in issues)
    print(f"review issues: {level['error']} errors, {level['warning']} warnings -> 04_review_issues{suffix}.csv")
    if sources["suggestion_not_reviewed"]:
        print(f"PROVISIONAL: {sources['suggestion_not_reviewed']} cells use unreviewed suggestions. "
              "Do not report these numbers as final.")
    elif sources["pending"]:
        print(f"{sources['pending']} cells still pending review.")
    print(f"-> {args.outdir}")
    if level["error"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
