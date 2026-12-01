"""Step 6 - Seed-based annotation task (Spain as seed country).

For every basket line, two Spanish products are taken as SEEDS: the standard
Carrefour own-brand product and the standard leading-brand product, as ranked
by the step-3 engine (fallbacks are documented in SEED_RULES). Each seed is
then paired with each target country (France, Italy, Romania): one pair is one
ANNOTATION UNIT. For every unit the script shortlists up to 5 candidate products
of the same basket line in the target country; the annotator picks the one that
matches the seed (or none) and labels the match following annotation/codebook.md.

Blinding: the annotator workbooks contain no suggestion, score or internal id,
and the candidates of each unit are shown in a random (but fixed) order. The
mapping from letters to products is kept in annotation/key.csv, outside the
workbooks. Pilot units come from extra seeds, so the main set stays unseen.

Input : data/02_basket_products.csv, data/03_candidates.csv,
        annotation/translations_es.csv (optional Spanish gloss of candidate names)
Output: annotation/annotator_A.xlsx, annotation/annotator_B.xlsx (identical, one per annotator)
        annotation/key.csv, annotation/seeds.csv, annotation/translations_todo.csv
Run   : python wrangling/06_make_annotation_task.py [--force]
"""
import argparse
import csv
import importlib
import random
import sys

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from config import BASKET, DATA, ROOT

engine = importlib.import_module("03_generate_candidates")  # reuse its product preparation

OUT = ROOT / "annotation"
SEED_COUNTRY = "es"
TARGETS = ("fr", "it", "ro")
NAMES = {"es": "Spain", "fr": "France", "it": "Italy", "ro": "Romania"}
MAX_CANDIDATES = 5
LETTERS = "ABCDE"
PILOT_LINES = 5
RANDOM_SEED = 2026
ANNOTATORS = ("A", "B")
SEED_RULES = ("own_brand: first ES private_label candidate of step 3 whose suggestion is not 'unmatched' "
              "(Coca-Cola and Nutella have no own brand: first leading_brand candidate). "
              "leading_brand: first ES leading_brand candidate whose suggestion is not 'unmatched'; "
              "if none (fresh produce, chicken, eggs) the next valid own-brand candidate of a similar size, "
              "role own_brand_alt.")
HEAD = ["unit", "basket line", "", "product", "translation (es)", "brand", "size", "price EUR",
        "EUR per kg / l / unit", "barcode", "same barcode as seed", "MATCH", "LABEL", "CONFIDENCE", "COMMENT"]


def load():
    with open(DATA / "02_basket_products.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    engine.prepare(rows)
    for r in rows:
        total = float(r["total_qty"]) if r["total_qty"] else None
        r["per_unit"] = total / r["packs"] if total else None
    with open(DATA / "03_candidates.csv", encoding="utf-8-sig") as f:
        ranked = [c for c in csv.DictReader(f) if c["country"] == SEED_COUNTRY and c["row_id"]]
    return rows, ranked


def choose_seeds(rows, ranked):
    by_id = {r["row_id"]: r for r in rows}

    def valid(profile, item, exclude=()):
        pool = sorted((c for c in ranked if c["basket_item"] == item and c["profile"] == profile),
                      key=lambda c: int(c["rank"]))
        return [c["row_id"] for c in pool if c["suggested_label"] != "unmatched" and c["row_id"] not in exclude]

    seeds = []
    for rule in BASKET:
        item = rule["item"]
        own = valid("private_label", item) or valid("leading_brand", item)
        first = own[0]
        brand = valid("leading_brand", item, exclude={first})
        role2 = "leading_brand"
        if not brand:  # second own-brand product, preferably of a similar size to the first seed
            alts = valid("private_label", item, exclude={first})
            close = [a for a in alts if engine.similarity(by_id[a]["per_unit"], by_id[first]["per_unit"]) >= 0.5]
            brand, role2 = close or alts, "own_brand_alt"
        role1 = "own_brand" if valid("private_label", item) else "leading_brand"
        seeds += [dict(rule=rule, role=role1, row=by_id[first]), dict(rule=rule, role=role2, row=by_id[brand[0]])]
    return seeds


def pilot_seeds(rows, seeds):
    rng = random.Random(RANDOM_SEED)
    used = {s["row"]["row_id"] for s in seeds}
    pools = {rule["id"]: sorted((r for r in rows if r["country"] == SEED_COUNTRY and r["basket_item"] == rule["item"]
                                 and r["plain"] and r["row_id"] not in used), key=lambda r: r["row_id"])
             for rule in BASKET}
    lines = rng.sample([rule for rule in BASKET if pools[rule["id"]]], PILOT_LINES)  # lines with a spare product
    return [dict(rule=rule, role="pilot", row=rng.choice(pools[rule["id"]]))
            for rule in sorted(lines, key=lambda r: r["id"])]


def affinity(seed, cand):
    """How close a candidate is to the seed. Used ONLY to shortlist; never shown to annotators."""
    score = 0.0
    if seed["ean_status"] == "valid_gtin" and cand["ean"] == seed["ean"]:
        score += 2.0
    if cand["qty_basis"] == seed["qty_basis"] and cand["per_unit"] and seed["per_unit"]:
        score += 0.6 * max(engine.similarity(cand["per_unit"], seed["per_unit"]),
                           engine.similarity(float(cand["total_qty"]), float(seed["total_qty"])))
    else:
        score -= 0.5
    score += 0.4 if bool(cand["spec_issues"]) == bool(seed["spec_issues"]) else 0.0
    score += 0.25 if cand["is_pl"] == seed["is_pl"] else 0.0
    score += 0.5 if seed["brand_key"] and cand["brand_key"] == seed["brand_key"] else 0.0
    if not cand["unit_price_eur"]:
        score -= 0.3
    return score


def shortlist(seed, pool):
    """Up to 5 candidates: same barcode first, then by affinity, making sure the list holds the
    closest own-brand product, the closest branded product and the cheapest standard product."""
    ranked = sorted(pool, key=lambda c: (-affinity(seed, c), c["row_id"]))
    picks = [c for c in ranked if seed["ean_status"] == "valid_gtin" and c["ean"] == seed["ean"]][:1]
    must = [next((c for c in ranked if c["is_pl"]), None), next((c for c in ranked if not c["is_pl"]), None),
            min((c for c in pool if c["plain"]), key=lambda c: float(c["unit_price_eur"]), default=None)]
    for c in ranked[:2] + must + ranked:
        if c is not None and c not in picks and len(picks) < MAX_CANDIDATES:
            picks.append(c)
    return picks


def size_text(r):
    return engine.pack_text(r) if r["total_qty"] else "unknown"


def unit_price_text(r):
    return f"{float(r['unit_price_eur']):.2f} / {r['qty_basis']}" if r["unit_price_eur"] else "unknown"


def brand_text(r):
    return r["brand_raw"] or r["brand_key"] or ("Carrefour" if r["is_pl"] else "")


def build_units(rows, seeds, prefix):
    units = []
    for n, seed in enumerate(seeds):
        s = seed["row"]
        for country in TARGETS:
            pool = [r for r in rows if r["country"] == country and r["basket_item"] == s["basket_item"]]
            picks = shortlist(s, pool)
            random.Random(f"{RANDOM_SEED}-{s['row_id']}-{country}").shuffle(picks)
            units.append(dict(id=f"{prefix}{len(units) + 1:03d}", seed=seed, country=country, candidates=picks))
    return units


def load_translations():
    path = OUT / "translations_es.csv"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8-sig") as f:
        return {r["name_raw"]: r["translation_es"] for r in csv.DictReader(f)}


GREY, SEED_FILL, INPUT = (PatternFill("solid", fgColor=c) for c in ("F2F2F2", "D9E1F2", "FFF2CC"))
THIN = Side(style="thin", color="BFBFBF")


def write_sheet(ws, units, translations):
    ws.append(HEAD)
    for i, cell in enumerate(ws[1], 1):
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    widths = [7, 16, 12, 50, 40, 18, 16, 9, 12, 15, 10, 9, 12, 12, 40]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    match_dv = DataValidation(type="list", formula1=f'"{",".join(LETTERS)},none"', allow_blank=True)
    label_dv = DataValidation(type="list", formula1='"identical,equivalent,unmatched"', allow_blank=True)
    conf_dv = DataValidation(type="list", formula1='"high,medium,low"', allow_blank=True)
    for dv in (match_dv, label_dv, conf_dv):
        ws.add_data_validation(dv)
    for u in units:
        s = u["seed"]["row"]
        ws.append([u["id"], s["basket_item"].replace("_", " "), f"SEED ES -> {u['country'].upper()}", s["name_raw"],
                   "", brand_text(s), size_text(s), float(s["price_eur"]), unit_price_text(s), s["ean"], "",
                   "", "", "", ""])
        top = ws.max_row
        for cell in ws[top]:
            cell.fill, cell.border = SEED_FILL, Border(top=THIN)
        ws[f"A{top}"].font = ws[f"D{top}"].font = Font(bold=True)
        for col in "LMNO":
            ws[f"{col}{top}"].fill = INPUT
        match_dv.add(f"L{top}")
        label_dv.add(f"M{top}")
        conf_dv.add(f"N{top}")
        for letter, c in zip(LETTERS, u["candidates"]):
            same = "YES" if s["ean_status"] == "valid_gtin" and c["ean"] == s["ean"] else ""
            ws.append(["", "", letter, c["name_raw"], translations.get(c["name_raw"], ""), brand_text(c), size_text(c),
                       float(c["price_eur"]) if c["price_eur"] else None, unit_price_text(c),
                       c["ean"] or ("no barcode" if c["country"] == "ro" else ""), same])
            ws[f"C{ws.max_row}"].alignment = Alignment(horizontal="center")
            ws[f"C{ws.max_row}"].font = Font(bold=True)
        if not u["candidates"]:
            ws.append(["", "", "", "(no product of this basket line was collected in this country)"])
        ws.append([])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=cell.column in (4, 5, 15), vertical="top",
                                       horizontal=cell.alignment.horizontal)
        row[7].number_format = "0.00"
    ws.freeze_panes = "D2"


INSTRUCTIONS = [
    "ANNOTATION TASK - Same basket, different countries",
    "",
    "Read annotation/codebook.md before starting. Work ALONE: do not discuss units with the other annotator until both have finished.",
    "",
    "Each unit (blue row) is a Spanish SEED product and a target country. Below it, up to 5 candidate products (A-E) from that country.",
    "Fill the yellow cells of the blue row only:",
    "  MATCH       the letter of the candidate that matches the seed, or 'none'",
    "  LABEL       identical / equivalent / unmatched (see the codebook)",
    "  CONFIDENCE  high / medium / low",
    "  COMMENT     optional: doubts, or why you chose a candidate in a hard case",
    "Rules: MATCH = none always goes with LABEL = unmatched. Romanian products have no barcode, so they can never be identical.",
    "Prices are in EUR (Romanian lei converted at the ECB rate). The Spanish translation is an automatic aid: the product name is what counts.",
    "",
    "Sheet 'pilot': 15 practice units. Annotate them first, then meet the other annotator to compare and adjust the codebook.",
    "Sheet 'main': the units used for the agreement statistics. Annotate them after the pilot discussion.",
    "Do not change the order of rows, insert rows or edit grey/blue cells: the answers are read back by script.",
]


def write_workbook(path, pilot, main, translations, annotator):
    wb = Workbook()
    ws = wb.active
    ws.title = "instructions"
    for line in INSTRUCTIONS:
        ws.append([line])
    ws.append([])
    ws.append([f"Annotator: {annotator}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 140
    write_sheet(wb.create_sheet("pilot"), pilot, translations)
    write_sheet(wb.create_sheet("main"), main, translations)
    wb.save(path)


def has_answers(path):
    if not path.exists():
        return False
    wb = load_workbook(path, read_only=True)
    return any(any(v not in (None, "") for v in row[11:15])
               for name in ("pilot", "main") for row in wb[name].iter_rows(min_row=2, values_only=True))


def main():
    parser = argparse.ArgumentParser(description="Build the seed-based annotation workbooks.")
    parser.add_argument("--force", action="store_true", help="overwrite workbooks that already contain answers")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    books = {a: OUT / f"annotator_{a}.xlsx" for a in ANNOTATORS}
    if not args.force and any(has_answers(p) for p in books.values()):
        sys.exit("An annotator workbook already contains answers. Rename it or use --force.")

    rows, ranked = load()
    seeds = choose_seeds(rows, ranked)
    pilot = build_units(rows, pilot_seeds(rows, seeds), "P")
    main_units = build_units(rows, seeds, "U")
    translations = load_translations()

    with open(OUT / "seeds.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["set", "basket_id", "basket_item", "seed_role", "row_id", "name", "brand", "size",
                    "unit_price_eur", "qty_basis", "ean", "ean_status"])
        for set_name, group in (("pilot", pilot), ("main", main_units)):
            for u in group[::len(TARGETS)]:
                s = u["seed"]["row"]
                w.writerow([set_name, u["seed"]["rule"]["id"], s["basket_item"], u["seed"]["role"], s["row_id"],
                            s["name_raw"], brand_text(s), size_text(s), s["unit_price_eur"], s["qty_basis"],
                            s["ean"], s["ean_status"]])
    with open(OUT / "key.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["unit", "set", "basket_item", "seed_role", "seed_row_id", "seed_ean", "target_country",
                    "letter", "candidate_row_id", "candidate_name", "candidate_ean", "candidate_ean_status",
                    "same_ean", "candidate_is_own_brand", "candidate_standard_variant", "candidate_unit_price_eur",
                    "candidate_qty_basis"])
        for set_name, group in (("pilot", pilot), ("main", main_units)):
            for u in group:
                s = u["seed"]["row"]
                for letter, c in zip(LETTERS, u["candidates"]):
                    w.writerow([u["id"], set_name, s["basket_item"], u["seed"]["role"], s["row_id"], s["ean"],
                                u["country"], letter, c["row_id"], c["name_raw"], c["ean"], c["ean_status"],
                                "yes" if s["ean_status"] == "valid_gtin" and c["ean"] == s["ean"] else "",
                                "yes" if c["is_pl"] else "", "yes" if c["plain"] else "", c["unit_price_eur"],
                                c["qty_basis"]])
    names = sorted({c["name_raw"] for u in pilot + main_units for c in u["candidates"]})
    todo = [n for n in names if n not in translations]
    country_of = {r["name_raw"]: r["country"] for r in rows}
    with open(OUT / "translations_todo.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["country", "name_raw"])
        w.writerows(sorted((country_of[n], n) for n in todo))
    for annotator, path in books.items():
        write_workbook(path, pilot, main_units, translations, annotator)

    print(f"seeds: {len(seeds)} main + {len(pilot) // len(TARGETS)} pilot | units: {len(main_units)} main, {len(pilot)} pilot")
    sizes = [len(u["candidates"]) for u in main_units]
    print(f"candidates per unit: min {min(sizes)}, max {max(sizes)}, mean {sum(sizes) / len(sizes):.1f}")
    print(f"units with a same-barcode candidate: {sum(any(c['ean'] == u['seed']['row']['ean'] and u['seed']['row']['ean_status'] == 'valid_gtin' for c in u['candidates']) for u in main_units)}")
    print(f"translations: {len(names) - len(todo)} of {len(names)} names ({len(todo)} missing -> translations_todo.csv)")
    print(f"-> {', '.join(str(p) for p in books.values())}")


if __name__ == "__main__":
    main()
