"""Apply documented post-annotation decisions without rewriting either annotator.

Only explicitly applied ledger entries affect outputs. Later web prices and
variable-weight reconstructions are deliberately excluded from historical costs.
"""
import json

from config import ROOT


def load_review(folder=None):
    path = (folder or ROOT / "annotation") / "evidence_review.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def enrich_products(products, review):
    for update in review.get("applied_product_updates", []):
        product = products[update["row_id"]]
        if product["name_raw"] != update["expected_name"]:
            raise ValueError(f"Evidence refers to a stale product: {update['row_id']}")
        if product["qty_basis"] or product["total_qty"]:
            raise ValueError(f"Refusing to overwrite an existing basis: {update['row_id']}")
        # These entries recover an explicit per-kg basis from the ORIGINAL name.
        if "per kg" not in product["name_norm"]:
            raise ValueError(f"No explicit historical kilogram basis: {update['row_id']}")
        product.update(qty_basis="kg", total_qty=1, pack_count=1, unit_size=1,
                       unit_size_unit="kg", size_source="original_name_per_kg",
                       unit_price_eur=product["price_eur"])
    return products


def apply_decisions(rows, products, review):
    by_unit = {r["unit"]: r for r in rows}
    seen = set()
    for decision in review.get("recommendations", []):
        if decision.get("status") != "applied":
            continue
        match = products[decision["row_id"]]
        for unit in decision["units"]:
            if unit in seen:
                raise ValueError(f"Conflicting evidence decisions for {unit}")
            seen.add(unit)
            row = by_unit[unit]
            if (row["target_country"] != match["country"] or
                    row["basket_item"] != match["basket_item"]):
                raise ValueError(f"Evidence candidate does not belong to {unit}")
            row.update(label=decision["recommended_label"], source="evidence_review",
                       confidence=decision.get("confidence", "medium"),
                       note=decision["final_comment"], match_row_id=match["row_id"],
                       match_name=match["name_raw"], match_ean=match["ean"],
                       match_price_local=match["price_local"], match_currency=match["currency"],
                       match_price_eur=match["price_eur"],
                       match_unit_price_eur=match["unit_price_eur"],
                       unit_price_ratio_to_seed="")
            if (match["unit_price_eur"] and row["seed_unit_price_eur"] and
                    match["qty_basis"] == row["qty_basis"]):
                row["unit_price_ratio_to_seed"] = round(
                    float(match["unit_price_eur"]) / float(row["seed_unit_price_eur"]), 3)
    return rows
