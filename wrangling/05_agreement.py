"""Step 5 - Inter-annotator agreement, adjudication and final (gold) matches.

Mode 1 (default): read annotation/annotator_A.xlsx and annotator_B.xlsx, check every
answer against the codebook's consistency rules, and compute agreement on the
units both annotators answered validly:
  * Cohen's kappa on LABEL (identical / equivalent / unmatched), overall and by country
  * percentage agreement on MATCH (which candidate, or none) and on MATCH + LABEL
Writes annotation/agreement_<sheet>.md and annotation/adjudication_<sheet>.xlsx, a
sheet listing every disagreement with both answers and empty FINAL cells.

Mode 2 (--gold): after the annotators have filled the FINAL cells of
annotation/adjudication_main.xlsx, combine agreed and adjudicated units into
data/05_gold_matches.csv, one row per unit, with seed and matched product prices.

Run: python wrangling/05_agreement.py [--sheet main|pilot] [--gold] [--dir DIR] [--force]
Exit code 1 when an annotation has errors (agreement is still computed on valid units).
"""
import argparse
import csv
import sys
from evidence_review import apply_decisions, enrich_products, load_review
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config import DATA, ROOT

ANNOTATORS = ("A", "B")
LABELS = ("identical", "equivalent", "unmatched")
CONFIDENCE = ("high", "medium", "low")
LETTERS = "ABCDE"
COUNTRY_NAMES = {"fr": "France", "it": "Italy", "ro": "Romania"}


def read_answers(path, sheet):
    """Return {unit: answer} from one annotator workbook. Columns: A unit, L-O answers."""
    ws = load_workbook(path, read_only=True, data_only=True)[sheet]
    answers = {}
    for number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        unit = row[0]
        if not unit:
            continue
        value = lambda i: "" if len(row) <= i or row[i] is None else str(row[i]).strip()
        answers[str(unit)] = dict(match=value(11).upper() if value(11).lower() != "none" else "none",
                                  label=value(12).lower(), confidence=value(13).lower(), comment=value(14),
                                  excel_row=number)
    return answers


def load_key(folder):
    with open(folder / "key.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    units, candidates = {}, {}
    for r in rows:
        units.setdefault(r["unit"], dict(set=r["set"], basket_item=r["basket_item"], seed_role=r["seed_role"],
                                         seed_row_id=r["seed_row_id"], country=r["target_country"]))
        candidates[(r["unit"], r["letter"])] = r
    return units, candidates


def check(answer, unit_id, unit, candidates):
    """Codebook consistency rules. Returns a list of problems (empty = valid)."""
    m, label, conf = answer["match"], answer["label"], answer["confidence"]
    if not (m or label or conf):
        return ["not answered"]
    problems = []
    if m != "none" and (m not in LETTERS or (unit_id, m) not in candidates):
        problems.append(f"MATCH '{m}' is not one of the candidates of this unit")
    if label not in LABELS:
        problems.append(f"LABEL '{label}' is not identical/equivalent/unmatched")
    if conf not in CONFIDENCE:
        problems.append(f"CONFIDENCE '{conf}' is not high/medium/low")
    if m == "none" and label in ("identical", "equivalent"):
        problems.append("MATCH none must go with LABEL unmatched")
    if m != "none" and label == "unmatched":
        problems.append("a matched letter must go with identical or equivalent (use none for unmatched)")
    if label == "identical" and (unit_id, m) in candidates and candidates[(unit_id, m)]["same_ean"] != "yes":
        problems.append("identical requires the same barcode as the seed"
                        + (" (Romania has no barcodes)" if unit["country"] == "ro" else ""))
    if conf == "low" and not answer["comment"]:
        problems.append("low confidence needs a COMMENT (warning)")
    return problems


def cohen_kappa(pairs):
    n = len(pairs)
    if not n:
        return None, None
    observed = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else 1.0
    return kappa, observed


def scale(kappa):
    if kappa is None:
        return "n/a"
    for limit, name in ((0, "poor"), (0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")):
        if kappa <= limit:
            return name
    return "almost perfect"


def fmt(x, pct=False):
    return "n/a" if x is None else (f"{100 * x:.1f} %" if pct else f"{x:.2f}")


def agreement(folder, sheet):
    units, candidates = load_key(folder)
    answers = {a: read_answers(folder / f"annotator_{a}.xlsx", sheet) for a in ANNOTATORS}
    sheet_units = [u for u in answers["A"] if u in units]
    problems = []
    valid = {}
    for u in sheet_units:
        ok = True
        for a in ANNOTATORS:
            ans = answers[a].get(u, dict(match="", label="", confidence="", comment="", excel_row=""))
            for p in check(ans, u, units[u], candidates):
                problems.append(dict(annotator=a, unit=u, excel_row=ans["excel_row"], problem=p))
                ok = ok and p.endswith("(warning)")
        if ok:
            valid[u] = (answers["A"][u], answers["B"][u])
    errors = [p for p in problems if not p["problem"].endswith("(warning)")]

    pairs = [(a["label"], b["label"]) for a, b in valid.values()]
    kappa, observed = cohen_kappa(pairs)
    same_match = sum(a["match"] == b["match"] for a, b in valid.values())
    same_both = sum(a["match"] == b["match"] and a["label"] == b["label"] for a, b in valid.values())
    n = len(valid)
    lines = [f"# Inter-annotator agreement - sheet `{sheet}`", "",
             f"Units: {len(sheet_units)}; answered validly by both annotators: {n}. "
             f"Annotation problems: {len(errors)} errors, {len(problems) - len(errors)} warnings.", "",
             "| Measure | Value |", "|---|---|",
             f"| Cohen's kappa, LABEL | {fmt(kappa)} ({scale(kappa)}) |",
             f"| Observed agreement, LABEL | {fmt(observed, True)} |",
             f"| Agreement on MATCH (same candidate or both none) | {fmt(same_match / n if n else None, True)} |",
             f"| Agreement on MATCH and LABEL | {fmt(same_both / n if n else None, True)} |", "",
             "Kappa scale: Landis and Koch (1977).", "", "## LABEL by country", "",
             "| Country | Units | Kappa | Observed |", "|---|---|---|---|"]
    for c, name in COUNTRY_NAMES.items():
        sub = [(a["label"], b["label"]) for u, (a, b) in valid.items() if units[u]["country"] == c]
        k, o = cohen_kappa(sub)
        lines.append(f"| {name} | {len(sub)} | {fmt(k)} | {fmt(o, True)} |")
    lines += ["", "## Confusion matrix (rows: annotator A, columns: annotator B)", "",
              "| A \\ B | " + " | ".join(LABELS) + " |", "|---|" + "---|" * len(LABELS)]
    confusion = Counter(pairs)
    for la in LABELS:
        lines.append(f"| {la} | " + " | ".join(str(confusion[(la, lb)]) for lb in LABELS) + " |")
    lines += ["", "## Agreement by basket line (MATCH and LABEL)", "", "| Line | Units | Agreed |", "|---|---|---|"]
    by_line = defaultdict(list)
    for u, (a, b) in valid.items():
        by_line[units[u]["basket_item"]].append(a["match"] == b["match"] and a["label"] == b["label"])
    for item, flags in sorted(by_line.items(), key=lambda kv: sum(kv[1]) / len(kv[1])):
        lines.append(f"| {item} | {len(flags)} | {sum(flags)} |")
    if problems:
        lines += ["", "## Annotation problems", "", "| Annotator | Unit | Excel row | Problem |", "|---|---|---|---|"]
        lines += [f"| {p['annotator']} | {p['unit']} | {p['excel_row']} | {p['problem']} |" for p in problems]
    (folder / f"agreement_{sheet}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return units, candidates, answers, valid, errors, dict(kappa=kappa, observed=observed, n=n,
                                                          match=same_match, both=same_both)


ADJ_HEAD = ["unit", "basket line", "country", "seed (ES)", "A: match", "A: product", "A: label", "A: confidence",
            "A: comment", "B: match", "B: product", "B: label", "B: confidence", "B: comment",
            "FINAL MATCH", "FINAL LABEL", "FINAL NOTE"]


def write_adjudication(path, units, candidates, valid, seed_names):
    wb = Workbook()
    ws = wb.active
    ws.title = "disagreements"
    ws.append(ADJ_HEAD)
    name = lambda u, m: candidates[(u, m)]["candidate_name"] if (u, m) in candidates else "-"
    for u, (a, b) in valid.items():
        if a["match"] == b["match"] and a["label"] == b["label"]:
            continue
        ws.append([u, units[u]["basket_item"], units[u]["country"].upper(), seed_names[units[u]["seed_row_id"]],
                   a["match"], name(u, a["match"]), a["label"], a["confidence"], a["comment"],
                   b["match"], name(u, b["match"]), b["label"], b["confidence"], b["comment"], "", "", ""])
    for i, cell in enumerate(ws[1], 1):
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        ws.column_dimensions[cell.column_letter].width = (40 if i in (4, 6, 11) else 26 if i in (9, 14, 17) else 11)
    final = PatternFill("solid", fgColor="FFF2CC")
    match_dv = DataValidation(type="list", formula1=f'"{",".join(LETTERS)},none"', allow_blank=True)
    label_dv = DataValidation(type="list", formula1='"identical,equivalent,unmatched"', allow_blank=True)
    ws.add_data_validation(match_dv)
    ws.add_data_validation(label_dv)
    for r in range(2, ws.max_row + 1):
        for col in "OPQ":
            ws[f"{col}{r}"].fill = final
        match_dv.add(f"O{r}")
        label_dv.add(f"P{r}")
        for cell in ws[r]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "E2"
    wb.save(path)


def has_finals(path):
    if not path.exists():
        return False
    ws = load_workbook(path, read_only=True)["disagreements"]
    return any(any(v not in (None, "") for v in row[14:17]) for row in ws.iter_rows(min_row=2, values_only=True))


def build_gold(folder, units, candidates, valid, products, out):
    ws = load_workbook(folder / "adjudication_main.xlsx", read_only=True, data_only=True)["disagreements"]
    finals, problems = {}, []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        u = str(row[0])
        m = str(row[14] or "").strip()
        m = "none" if m.lower() == "none" else m.upper()
        label = str(row[15] or "").strip().lower()
        ans = dict(match=m, label=label, confidence="high", comment=str(row[16] or ""))
        issues = [p for p in check(ans, u, units[u], candidates) if not p.endswith("(warning)")]
        if issues:
            problems.append(f"{u}: {'; '.join(issues)}")
        finals[u] = ans
    if problems:
        sys.exit("Adjudication incomplete or inconsistent:\n  " + "\n  ".join(problems))
    rows = []
    for u, (a, b) in valid.items():
        if a["match"] == b["match"] and a["label"] == b["label"]:
            final, source = a, "agreed"
            confidence = min((a["confidence"], b["confidence"]), key=CONFIDENCE.index)
            note = " | ".join(x for x in (a["comment"], b["comment"]) if x)
        else:
            final, source, confidence, note = finals[u], "adjudicated", "", finals[u]["comment"]
        seed = products[units[u]["seed_row_id"]]
        cand = candidates.get((u, final["match"]))
        match = products.get(cand["candidate_row_id"]) if cand else None
        ratio = ""
        if match and seed["unit_price_eur"] and match["unit_price_eur"] and seed["qty_basis"] == match["qty_basis"]:
            ratio = round(float(match["unit_price_eur"]) / float(seed["unit_price_eur"]), 3)
        rows.append(dict(unit=u, basket_item=units[u]["basket_item"], seed_role=units[u]["seed_role"],
                         target_country=units[u]["country"], label=final["label"], source=source,
                         confidence=confidence, note=note,
                         seed_row_id=seed["row_id"], seed_name=seed["name_raw"], seed_ean=seed["ean"],
                         seed_price_eur=seed["price_eur"], seed_unit_price_eur=seed["unit_price_eur"],
                         qty_basis=seed["qty_basis"],
                         match_row_id=match["row_id"] if match else "", match_name=match["name_raw"] if match else "",
                         match_ean=match["ean"] if match else "", match_price_local=match["price_local"] if match else "",
                         match_currency=match["currency"] if match else "",
                         match_price_eur=match["price_eur"] if match else "",
                         match_unit_price_eur=match["unit_price_eur"] if match else "",
                         unit_price_ratio_to_seed=ratio))
    review = load_review(folder)
    enrich_products(products, review)
    rows = apply_decisions(rows, products, review)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description="Inter-annotator agreement, adjudication and gold matches.")
    parser.add_argument("--sheet", choices=("main", "pilot"), default="main")
    parser.add_argument("--gold", action="store_true", help="build the gold matches from the filled adjudication")
    parser.add_argument("--dir", type=Path, default=ROOT / "annotation", help="annotation folder")
    parser.add_argument("--out", type=Path, default=DATA / "05_gold_matches.csv")
    parser.add_argument("--force", action="store_true", help="overwrite an adjudication file with FINAL answers")
    args = parser.parse_args()

    with open(DATA / "02_basket_products.csv", encoding="utf-8-sig") as f:
        products = {r["row_id"]: r for r in csv.DictReader(f)}
    units, candidates, answers, valid, errors, stats = agreement(args.dir, args.sheet)
    n = stats["n"]
    print(f"sheet {args.sheet}: {n} units answered validly by both annotators ({len(errors)} annotation errors)")
    if n:
        print(f"Cohen's kappa (LABEL): {fmt(stats['kappa'])} - {scale(stats['kappa'])}; "
              f"observed {fmt(stats['observed'], True)}")
        print(f"same MATCH: {stats['match']}/{n}; same MATCH and LABEL: {stats['both']}/{n} "
              f"-> {n - stats['both']} disagreements")
    print(f"report -> {args.dir / f'agreement_{args.sheet}.md'}")

    adjudication = args.dir / f"adjudication_{args.sheet}.xlsx"
    if args.gold:
        if args.sheet != "main":
            sys.exit("--gold only applies to the main sheet")
        if errors or n < len([u for u in units if units[u]["set"] == "main"]):
            sys.exit("Every main unit must be answered validly by both annotators before building the gold matches.")
        rows = build_gold(args.dir, units, candidates, valid, products, args.out)
        counts = Counter((r["target_country"], r["label"]) for r in rows)
        for c in COUNTRY_NAMES:
            print(f"  {c}: " + ", ".join(f"{l} {counts[(c, l)]}" for l in LABELS))
        print(f"gold matches ({len(rows)} units) -> {args.out}")
    elif has_finals(adjudication) and not args.force:
        print(f"{adjudication.name} already has FINAL answers: not overwritten (use --force)")
    elif n:
        seed_names = {k: v["name_raw"] for k, v in products.items()}
        write_adjudication(adjudication, units, candidates, valid, seed_names)
        print(f"disagreements to resolve -> {adjudication}")
    if errors:
        print(f"{len(errors)} annotation errors: see the report and fix them in the annotator workbooks.")
        sys.exit(1)


if __name__ == "__main__":
    main()
