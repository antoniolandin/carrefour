# Carrefour shopping basket across Europe

Scrapers, data wrangling and annotation used to compare the price of a 22-item shopping basket (`cesta.csv`) in Carrefour Spain, France, Italy and Romania.

## Repository structure

| Folder | Content |
|---|---|
| `es/`, `fr/`, `it/`, `ro/` | Scraper of each country and its raw results |
| `wrangling/` | Data pipeline (steps 01–13) and shared settings (`config.py`) |
| `annotation/` | Annotation task: codebook, annotator workbooks, key, seeds and translations |
| `data/` | Output of every pipeline step, prefixed with its step number |
| `report/` | LaTeX report (`main.tex`, `references.bib`, `figures/`) |

## Installation

```bash
pip install -r requirements.txt
```

## Pipeline

Run the listed steps from the repository root, in order (step 12 was an experimental quantity comparison and is omitted):

| Step | Script | Output in `data/` |
|---|---|---|
| 01 | `wrangling/01_standardize.py` | `01_standardized.csv`: the four countries in one common schema |
| 02 | `wrangling/02_filter_basket.py` | `02_basket_products.csv`: products assigned to a basket line (`02_excluded.csv`, `02_coverage.csv`) |
| 03 | `wrangling/03_generate_candidates.py` | `03_candidates.csv`: ranked candidate products per line, profile and country |
| 04 | `wrangling/04_make_annotation_task.py` | annotator workbooks, `key.csv` and `seeds.csv` in `annotation/` |
| 05 | `wrangling/05_agreement.py` | agreement report and adjudication sheet in `annotation/`; with `--gold`, `05_gold_matches.csv` |
| 06 | `wrangling/06_build_master.py` | `06_master_basket.csv`: one product per basket line, profile and country |
| 07 | `wrangling/07_basket_analysis.py` | coverage summaries, same-item summaries, profile differences and `report/figures/basket_cost.pdf` |
| 08 | `wrangling/08_inflation.py` | `08_inflation_benchmark.csv`, source manifest and `report/figures/inflation_benchmark.pdf` |
| 09 | `wrangling/09_coverage_matrix.py` | coverage matrix data, summary and `report/figures/coverage_matrix.pdf` |
| 10 | `wrangling/10_item_price_comparison.py` | item-price comparisons, price ranges and `report/figures/item_price_comparison.pdf` |
| 11 | `wrangling/11_inflation_trends.py` | monthly HICP trend data and `report/figures/inflation_trends.pdf` |
| 13 | `wrangling/13_basket_history.py` | estimated 2020–2025 basket costs, observed 2026 anchor and `basket_history.pdf` |

Steps 04 and 05 involve manual work:

1. Step 04 creates `annotation/annotator_A.xlsx` and `annotation/annotator_B.xlsx`. Two annotators fill them independently, following `annotation/codebook.md`. Step 04 refuses to overwrite workbooks that already contain answers unless `--force` is given.
2. `python wrangling/05_agreement.py` checks the answers, computes the agreement and writes `annotation/adjudication_main.xlsx` with the disagreements.
3. The annotators resolve every disagreement together and fill the FINAL cells of that file.
4. `python wrangling/05_agreement.py --gold` writes the final matches, which steps 06 and 07 use.

## Supplementary evidence review

The 15 December 2026 review is recorded in `annotation/evidence_review.json`
and the report's supplementary evidence subsection. It checks all 31 Italian
and Romanian tomato records, identifies omitted candidates, recovers banana
price-basis information, and verifies the salt content of Soresina butter and
the organic status of Ecocesta corn flakes.

Steps 05 (`--gold`) and 06 apply ledger entries marked `applied`. The original
annotator and adjudication workbooks remain unchanged: the ledger records the
subsequent final review, including candidates outside the original A–E shortlist,
and retains the preceding final decisions. Later decisions do not enter the
agreement calculation; their final-match source is `evidence_review`.

Romanian tomato kilogram bases are recovered from the original names. Later
banana prices and inferred Italian variable weights are recorded separately and
excluded from the main historical comparison. No original collected price is
replaced. Run steps 05 with `--gold`, then 06 and 07 to reproduce 15 common
economy lines and 16 common brand lines. Tomatoes and bananas now have accepted
matches but remain excluded from totals until missing historical kilogram prices
are established. The French corn-flake choice uses verified organic VRACBIO;
Barnhouse's organic status remains open.

## Calculation assumptions and fair profile comparison

The active quantities in `wrangling/config.py::WEEKLY_QTY` define the revised
illustrative fixed basket selected on 16 December 2026 after comparison with
MAPA 2024 household-purchase averages. They are analyst choices, not direct
estimates or uniform roundings of those averages, validated adult needs or a
complete food budget. Main results and figures use only this scenario.

| Item | Weekly quantity | Item | Weekly quantity |
|---|---:|---|---:|
| Spaghetti | 0.25 kg | Corn flakes | 0.1 kg |
| Rice | 0.25 kg | Still water | 6 l |
| Olive oil | 0.1 l | Chicken breast | 0.2 kg |
| Wheat flour | 0.1 kg | Fresh tomatoes | 0.25 kg |
| White sugar | 0.05 kg | Potatoes | 0.5 kg |
| Ground coffee | 0.05 kg | Apples | 0.25 kg |
| Crushed tomato | 0.075 kg | Bananas | 0.25 kg |
| Tuna | 0.1 kg | Eggs | 6 units |
| Whole milk | 0.5 l | Sliced bread | 0.2 kg |
| Plain yogurt | 0.2 kg | Coca-Cola | 0.5 l |
| Butter | 0.05 kg | Nutella | 0.025 kg |

Weekly cost is the sum of `unit price × weekly quantity`. This allows fractional
packs and describes the cost of the assumed quantities, not the cash needed to
buy whole packs at the checkout. Annualised cost is **52 identical weeks at
observed prices**, not a forecast or a measurement of annual expenditure.
The price index is an unweighted geometric mean of item price relatives,
centred on the four-country geometric mean. It is not a national cost-of-living
index and does not use the assumed consumption weights.

Step 07 now produces two views:

- `07_basket_lines.csv` / `07_basket_summary.csv`: coverage within each profile,
  currently 15 economy items and 16 brand items. Compare countries within a
  profile; do not infer a brand premium from these unequal basket totals.
- `07_same_items_lines.csv` / `07_same_items_summary.csv`: exactly the same 15
  items and quantities in both profiles and all four countries. Corn flakes,
  the extra item available only in the brand basket, are excluded from this view.
- `07_profile_comparison.csv`: brand minus economy costs and percentage
  differences, calculated using that same-item comparison. Small differences
  from subtracting displayed totals can result from rounding at the end.
- `report/figures/basket_cost.pdf` / `.png`: the same-item comparison, with the
  price and income reference periods printed on the figure.

“Economy” and “brand” describe matching profiles, not guaranteed cheapest and
most expensive products. Coca-Cola and Nutella use their named brands in both;
fresh products use the same profile where no separate leading-brand seed exists.
National-brand substitutes may be used where no qualifying own brand was found.

The four income values were verified directly against Eurostat `ilc_di03` on
15 December 2026: Spain EUR 20,367; France EUR 26,459; Italy EUR 22,062;
Romania EUR 8,187 per year. The original values were correct. The exact API
response and query are saved in `data/external/ilc_di03_income_2025.json` and
`data/external/income_provenance.json`; configuration reads the saved snapshot
offline. The selected measure is median equivalised annual income, total
population, both sexes, EUR, not mean wages or purchasing power standards.

EU-SILC **2025** refers to income earned in **2024**. Price dates are commit-date
proxies: Spain 11 November, France and Romania 13 November, Italy 14 November
2026; exact scrape timestamps were not saved. Spain's fallback date was corrected
to match its actual source commit. Current income ratios are therefore explicitly
labelled **unadjusted cross-period benchmarks**, not measured 2026 affordability.
Romanian income and basket euro conversions also refer to different periods;
their ratio can reflect exchange-rate changes. A later same-period adjustment
should use Romanian local-currency amounts consistently.

The original step-07 results remain unadjusted. Step 08 adds the separate HICP
scenario below without changing prices, quantities, matches or step-07 files.

## Food-price adjustment to the 2024 income period

Run `python3 wrangling/08_inflation.py` after step 07. It uses saved Eurostat
`prc_hicp_minr`, CP01 (food and non-alcoholic beverages), I25, monthly indices.
The official response is saved as `data/external/hicp_food_2024_2026.json`,
retrieved 16 December 2026; source URLs, checksums and period rules are retained
in `inflation_provenance.json`. Ordinary execution is offline.

For each country: factor = October 2026 food HICP / mean of all 12 months in
2024. October is the latest common non-estimated, non-forecast, non-provisional
month at or before November collection. Food-price changes are ES 5.70%,
FR 2.86%, IT 6.42%, RO 11.95%. The one-month lag is explicit.

Adjusted basket cost = observed cost / factor. Adjusted income share =
100 × adjusted weekly local cost × 52 / observed 2024 local income.
Income is not increased or estimated. Romanian ratios use original RON prices
and RON income; adjusted EUR costs use collection-date FX for display only.
This estimates 2024 food-price equivalents using a national category index,
not actual historical SKU prices or actual 2026 affordability. Step-07 observed
2026 costs remain unchanged. No general-inflation income scenario is used.

| Country | Economy adjusted EUR/week | Brand adjusted EUR/week | Economy income share | Brand income share |
|---|---:|---:|---:|---:|
| Spain | 8.16 | 13.74 | 2.08% | 3.51% |
| France | 11.37 | 13.10 | 2.24% | 2.57% |
| Italy | 9.14 | 10.04 | 2.15% | 2.37% |
| Romania | 7.50 | 10.30 | 5.12% | 7.04% |

Step 08 exports adjusted weekly/annual local costs, EUR display costs, factors,
unchanged observed incomes, unadjusted/adjusted shares and currency effects in
`08_inflation_benchmark.csv`. Its figure compares unadjusted and food-deflated
cost-to-income ratios with two bars, not hypothetical incomes.

## Coverage visualisation

Run `python3 wrangling/09_coverage_matrix.py` after steps 06 and 07. Step 08 is
not required for this figure. The script reads the existing final master and
the actual profile selections from step 07; it does not change annotations,
matches, prices or totals.

`report/figures/coverage_matrix.pdf` and `.png` show the original 22 basket
items against the four countries in two panels, economy and brand. Country
headers count individually comparable items; panel headings count items
comparable in all four countries. Categories are discrete, not a continuous
price heatmap:

- **C, blue:** reference seed or accepted match and usable unit price.
- **N, grey:** no accepted match among the collected candidates.
- **P, yellow:** accepted match but missing/unverified unit price or incompatible
  quantity basis. The current P cells are Italian tomatoes and Italian/Romanian
  bananas, in both profiles.

A common-basket row requires four C cells. Coverage is 15/22 economy lines and
16/22 brand lines; corn flakes account for the difference. N/P do not establish
that a product is unavailable in the country. C does not mean an identical EAN.

The design follows the class's Visualisation I/II principles: one clear question,
matrix layout, side-by-side panels with identical row/column order, categorical
colours plus explicit letters, readable horizontal labels and a self-contained
legend/caption. It uses no continuous colour bar for these categories. Vector
PDF and high-resolution PNG are exported. `data/09_coverage_matrix.csv` retains
all 176 cells and their product IDs/reasons; `data/09_coverage_summary.csv`
retains the eight profile-country summaries. The script rejects missing cells,
stale prices or contradictions with the common-basket flags.

## Item-level price comparison

Run `python3 wrangling/10_item_price_comparison.py` after step 07. It uses
`07_same_items_lines.csv`: the same 15 included items in economy and brand
profiles, with four comparable country prices for every item/profile. It
does not change source prices, matches, quantities or existing totals.

For each item and profile separately:

`reference price = (Spain × France × Italy × Romania unit prices) ** (1/4)`

`difference (%) = 100 × (country unit price / reference price − 1)`

The reference is the geometric mean, consistent with the step-07 relative-price
index. It is not the Spanish price, a population-weighted European average or
an inflation benchmark. Prices are compared only within an item on the same
EUR/kg, EUR/l or EUR/unit basis. The dimensionless percentages can then be
displayed together without mixing absolute milk and flour price units.

The figure uses two panels with the same item/country order and one shared,
symmetric diverging scale centred at zero: blue below the reference, white near
it, red above it. Cells display signed percentages rounded to whole numbers;
the CSV retains full calculation precision and the underlying unit prices.
The colour scale spans the full observed range without clipping. A reference
is recalculated for each profile, so comparing cell colours across panels does
not directly measure a brand premium. Repeated rows reflect the profiles'
documented use of the same fresh products, Coca-Cola and Nutella.

`data/10_item_price_comparison.csv` contains the 120 plotted cells, reference
prices and selected product names. `data/10_item_price_ranges.csv` records the
lowest/highest prices, tied countries and highest-versus-lowest percentage
for each of the 30 item-profile groups. The vector PDF and high-resolution PNG
are saved as `report/figures/item_price_comparison.*`.

Examples in the current data: selected Romanian economy yogurt is 80.08% above
its EUR 1.9547/kg reference (observed price EUR 3.52/kg); selected Spanish
brand-profile tuna is 62.79% above its reference; Romanian brand-profile flour
is 53.94% below its reference. These describe selected store/product observations,
including equivalent alternatives, not national average prices. Percentage gaps
do not measure contributions to basket cost: that also depends on the item's
reference price and assumed weekly quantity. No confidence intervals are implied.

The design follows the lecture's guidance on normalising data to the question,
matrix comparisons, diverging scales with a meaningful centre, consistent
panels, explicit labels and reproducible source tables.

## Food-price trends

Run `python3 wrangling/11_inflation_trends.py` after step 08. It uses the same
food/non-alcoholic beverage snapshot, checksum and target-month rule.
Each monthly index is divided by its country's 2024 annual average and
multiplied by 100. Four panels share axes, with monthly dots, no smoothing or
filled gaps, 2024 shading, a 100 reference line and direct endpoint labels.
The 136 observations cover January 2024–October 2026; endpoints are ES 105.70,
FR 102.86, IT 106.42, RO 111.95. These compare changes, not national absolute
price levels or the exact historical prices of our selected products.
Outputs: `11_inflation_trends.csv` and `report/figures/inflation_trends.*`.

## Estimated basket costs at 2020–2026 food-price levels

Run `python3 wrangling/13_basket_history.py` after 07 and 08. The retained
`hicp_food_2020_2026.json` contains monthly Eurostat CP01/I25 observations;
`basket_history_provenance.json` records URL, checksum and assumptions.

For 2020–2025: observed 2026 cost × annual-average national food HICP in year y
/ October 2026 food HICP. All twelve non-estimated monthly observations are
required. The 2026 endpoint is the observed November collection proxy, not a
full-year average. Extended data are checked against step 08 for consistency.
The 2024 point agrees with the existing deflated-cost calculation.

Outputs: `data/13_basket_history.csv` (56 rows) and
`report/figures/basket_history.pdf` / `.png`. Two profile panels share axes;
country colours, hollow estimated points, filled observed endpoints and dashed
connecting lines distinguish reconstruction from observations. Fixed products,
quantities and Romanian collection-date FX isolate the food-price adjustment.
These are not historical SKU prices or historical household expenditure; no
income estimates are made for other years. Step-07 observed costs are unchanged.

## Scrapers

Each country folder contains its own scraper. The Spanish one is run from its folder (`cd es && python main.py`) and writes `es/resultados/products.json`.
