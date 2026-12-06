# Carrefour shopping basket across Europe

Scrapers, data wrangling and annotation used to compare the price of a 22-item shopping basket (`cesta.csv`) in Carrefour Spain, France, Italy and Romania.

## Repository structure

| Folder | Content |
|---|---|
| `es/`, `fr/`, `it/`, `ro/` | Scraper of each country and its raw results |
| `wrangling/` | Data pipeline (steps 01–07) and shared settings (`config.py`) |
| `annotation/` | Annotation task: codebook, annotator workbooks, key, seeds and translations |
| `data/` | Output of every pipeline step, prefixed with its step number |
| `report/` | LaTeX report (`main.tex`, `references.bib`, `figures/`) |

## Installation

```bash
pip install -r requirements.txt
```

## Pipeline

Run every step from the repository root, in order:

| Step | Script | Output in `data/` |
|---|---|---|
| 01 | `wrangling/01_standardize.py` | `01_standardized.csv`: the four countries in one common schema |
| 02 | `wrangling/02_filter_basket.py` | `02_basket_products.csv`: products assigned to a basket line (`02_excluded.csv`, `02_coverage.csv`) |
| 03 | `wrangling/03_generate_candidates.py` | `03_candidates.csv`: ranked candidate products per line, profile and country |
| 04 | `wrangling/04_make_annotation_task.py` | annotator workbooks, `key.csv` and `seeds.csv` in `annotation/` |
| 05 | `wrangling/05_agreement.py` | agreement report and adjudication sheet in `annotation/`; with `--gold`, `05_gold_matches.csv` |
| 06 | `wrangling/06_build_master.py` | `06_master_basket.csv`: one product per basket line, profile and country |
| 07 | `wrangling/07_basket_analysis.py` | `07_basket_summary.csv`, `07_basket_lines.csv` and `report/figures/basket_cost.pdf` |

Steps 04 and 05 involve manual work:

1. Step 04 creates `annotation/annotator_A.xlsx` and `annotation/annotator_B.xlsx`. Two annotators fill them independently, following `annotation/codebook.md`. Step 04 refuses to overwrite workbooks that already contain answers unless `--force` is given.
2. `python wrangling/05_agreement.py` checks the answers, computes the agreement and writes `annotation/adjudication_main.xlsx` with the disagreements.
3. The annotators resolve every disagreement together and fill the FINAL cells of that file.
4. `python wrangling/05_agreement.py --gold` writes the final matches, which steps 06 and 07 use.

## Scrapers

Each country folder contains its own scraper. The Spanish one is run from its folder (`cd es && python main.py`) and writes `es/resultados/products.json`.
