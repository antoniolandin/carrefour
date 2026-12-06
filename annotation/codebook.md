# Annotation codebook — cross-country product matching

Version 1.0 (before pilot). Changes agreed after the pilot are recorded in the change log at the end.

## 1. Purpose

We want to know, for a product sold by Carrefour in Spain, which product sold by Carrefour in France, Italy and Romania is **the same product** or **a functionally equivalent product**, so that prices can be compared fairly. Two annotators label the same units independently; their agreement measures how reliable the matching is.

## 2. What you annotate

- **Seed**: a Spanish product (blue row). Spain is the seed country.
- **Unit**: one seed paired with one target country (France, Italy or Romania).
- **Candidates**: up to five products of the same basket line in the target country, labelled A–E. They were shortlisted automatically and are shown in random order. Their order means nothing.

For each unit fill the four yellow cells of the blue row:

| Cell | Values |
|---|---|
| MATCH | the letter of the candidate that matches the seed, or `none` |
| LABEL | `identical`, `equivalent` or `unmatched` |
| CONFIDENCE | `high`, `medium` or `low` |
| COMMENT | free text; required when confidence is `low` or when you used a tie-break rule (section 5) |

Consistency rules: `none` always goes with `unmatched`; a letter always goes with `identical` or `equivalent`.

Use only the information in the sheet (name, translation, brand, size, prices, barcode). Do not look products up on the web. The Spanish translation is an automatic aid: when it disagrees with the product name, the name wins.

## 3. Labels

**identical** — the candidate is the same product as the seed. All of:
1. the column *same barcode as seed* says `YES` (same valid EAN/GTIN barcode), and
2. the format is the same: same pack structure (single item vs multipack) and total size within ±5 %.

Romanian products have no barcode, so a Romanian candidate can never be `identical`.
Same barcode but a different size → use `equivalent` and write "same barcode, different size" in COMMENT.

**equivalent** — a different product that plays the same role in the basket. All of:
1. it belongs to the basket line and meets the line specification (section 6);
2. it shares the seed's **key attributes** for that line (section 6), and the general variant rules (section 4);
3. its size is acceptable: the size of one item is between half and twice the size of one seed item (a multipack of acceptable items is fine). For fresh produce sold by weight the size does not matter.

**unmatched** — no candidate is `identical` or `equivalent`. Also use it when the only possible match is doubtful: **when in doubt between `equivalent` and `unmatched`, choose `unmatched`** and explain in COMMENT. Doubtful matches must never be merged silently.

## 4. General variant rules (all lines)

| Situation | Rule |
|---|---|
| Organic (bio, ecológico, biologico) | Must match the seed: an organic candidate is not equivalent to a conventional seed, and vice versa. |
| Free-from: lactose-free, low-carb, protein-enriched, light / 0 % fat (where the line has a fat rule) | Must match the seed. |
| Gluten-free | Must match the seed for products that normally contain gluten (pasta, flour, bread, corn flakes with barley malt). For products that are naturally gluten-free (rice, sugar, milk, coffee, Nutella, tomato, tuna…) a "sin gluten / gluten free" claim is ignored: Spanish names add it to many such products. |
| Flavoured, sweetened, with added ingredients, ready meals, frozen or prepared versions | Never equivalent to a plain seed. |
| Premium or regional own-brand lines (Carrefour Extra / Original / Sensation, Reflets de France, Terre d'Italia, PDO/IGP, "gourmet") | Acceptable as equivalent, but only chosen when no standard candidate qualifies (tie-break 2 in section 5). |
| "Sin azúcar añadido / sans sucres ajoutés" on bread or corn flakes | Ignored (treated as the standard product). |
| Promotion wording in the name ("3+1", "al 2-lea -50%") | Ignored: it does not change the product. |
| Spanish names without decimal separators ("Agua 15 L") | Spanish names lost the decimal comma: "15 L" is 1.5 L. Trust the **size** column. |

## 5. Choosing among several valid candidates (tie-break rules, in order)

If more than one candidate qualifies as `equivalent`:
1. **Closest on the key attributes** of the line (section 6), e.g. UHT milk for a UHT seed, same rice grain shape, same tuna species, same apple variety.
2. **Same brand type**: the same brand as the seed if present; otherwise own brand ↔ own brand (Carrefour, Simpl, Carrefour Classic…) and national brand ↔ national brand. Standard lines before premium or regional lines.
3. **Closest size** to the seed (size of one item, then pack size).
4. **Lowest price per kg / l / unit**.

Write in COMMENT which rule decided when you used rule 2 or later.

A candidate with the same barcode always wins over any equivalent (it is `identical` if the format matches).

## 6. Line specifications

*Specification* = what any acceptable product must be. *Key attributes* = must be the same as the seed (otherwise `unmatched`). *Tie-break attributes* = preferred to match (rule 1), but may differ. *Not acceptable* = never equivalent.

| Line | Specification | Key attributes | Tie-break attributes | Not acceptable |
|---|---|---|---|---|
| Spaghetti | Dry durum-wheat spaghetti / spaghettini / spaghettoni | — | thickness number, bronze-drawn | egg pasta, wholemeal, legume/rice/corn pasta, quick-cook (3 min), fresh pasta |
| Rice | Plain white rice, dry | — | grain shape (round/medium vs long) | basmati, thai, jasmine, wild, brown, parboiled/quick-cook (5–10 min, "incollable"), pre-cooked or flavoured rice, broken rice |
| Olive oil | Extra virgin olive oil | extra virgin (vs refined "olive oil") | single variety (picual, hojiblanca…) | olive-pomace oil, blends with other oils, flavoured oil, spray |
| Wheat flour | White wheat flour for general use (ES harina de trigo, FR T45/T55, IT 00/0, RO 000/55) | — | type number | flours for a specific use (pizza, pastry, bread/strong, self-raising, anti-lump), wholemeal, other cereals |
| White sugar | White granulated sugar, loose in a bag | — | — | brown, cane, icing, cubes, sticks, sachets, sweeteners |
| Ground coffee | Roasted ground coffee | caffeinated (vs decaf) | arabica vs blend, intensity | beans, capsules, pods, instant, barley/chicory substitutes, flavoured |
| Crushed tomato | Crushed / pulped / finely chopped tomato, preserved (can, carton, jar) | — | fine vs chunky | passata (sieved), whole or diced peeled tomatoes, sauces, tomato with herbs/garlic, concentrate, dried tomatoes |
| Tuna in oil | Tuna in olive oil (olive or extra virgin olive) | oil type: olive (vs sunflower/vegetable) | species: light/yellowfin (claro, pinne gialle) vs white/albacore (blanco, albacora, germon) | tuna in water/brine, flavoured, salads, pâtés, ventresca/belly, bonito in glass jars as premium (tie-break only) |
| Whole milk | Cow's whole milk (about 3.5 % fat; "integral 3.5 %" in RO) | whole fat (1.5 % "integral" in RO is not whole) | heat treatment: UHT/long-life vs fresh/pasteurised/microfiltered | semi-skimmed, skimmed, lactose-free, goat/sheep, flavoured, growth/infant milk, plant drinks |
| Plain yogurt | Plain (natural, unsweetened, unflavoured) cow's-milk yogurt | not sweetened, not flavoured | fat level (whole vs low-fat), pot size | Greek/strained, skyr, kefir, fromage blanc, drinkable, with fruit/cereals/toppings, plant-based |
| Butter | Unsalted dairy butter (about 82 % fat) | unsalted (vs salted / demi-sel) | — | spreadable/soft, light (60 %), blends with oil, flavoured, ghee, margarine |
| Corn flakes | Plain toasted corn flakes cereal | not sugar-coated, not flavoured | — | frosted/sugared, chocolate, honey, with other grains (quinoa, buckwheat), granola, cereal bars |
| Mineral water | Still bottled water (natural mineral or spring water) | still (vs sparkling / lightly sparkling / "effervescente naturale") | mineral vs spring water | sparkling, flavoured, with added minerals or vitamins, large jugs > 5 l for a ≤ 2 l seed (size rule) |
| Chicken breast | Raw chicken breast, whole or in fillets/slices, plain | raw (vs cooked/roasted deli slices) | rearing (standard vs free-range/label rouge/corn-fed) | cooked, roasted, deli slices, breaded, marinated, minced, nuggets, sausages |
| Tomato | Fresh standard tomatoes (round, plum, vine, salad) | standard size (vs cherry/cocktail/datterino/small specialty tomatoes) | variety | cherry/cocktail/mini tomatoes for a standard seed, processed tomato |
| Potato | Fresh raw potatoes | fresh (vs frozen/prepared) | intended use (all-purpose, frying, baking), specialty/PDO | frozen fries, prepared or cooked potatoes, sweet potatoes, crisps |
| Apple | Fresh dessert apples of a common variety | fresh | variety, sold by kg vs per piece | apple products (juice, purée, dried) |
| Banana | Fresh dessert bananas | dessert banana (vs plantain / cooking banana) | origin (Canary vs Cavendish), sold by kg vs per piece | plantain, baby bananas for a standard seed, dried |
| Eggs | Fresh hen eggs | rearing system: barn (code 2) vs free-range (1) vs organic (0) vs cage (3) | size (M/L), pack count | quail eggs, liquid/boiled eggs, chocolate eggs |
| Sliced bread | White sliced sandwich bread (pan de molde, pain de mie, pancarrè, pâine toast) | white (vs wholemeal/whole grain) | crust (with vs crustless), size | wholemeal, seeds/multigrain, rye, brioche or milk bread, gluten-free, low-carb, hot-dog/burger buns, bread loaves that are not sandwich bread |
| Coca-Cola | Coca-Cola original (regular, with sugar) | original (vs Zero, Light, caffeine-free, flavoured) | bottle vs can, size | other colas, flavoured Coca-Cola (lemon, lime, cherry, vanilla) |
| Nutella | Nutella hazelnut-cocoa spread in a jar | spread (vs any other Nutella product) | jar size | biscuits, B-ready, donuts, croissants, ice cream, 15 g portions, vegan/plant-based for a regular seed, protein powders "Nutella flavour", other brands |

## 7. Confidence

- **high**: the decision follows directly from the rules and the information shown.
- **medium**: one relevant attribute has to be inferred from the name (e.g. the milk does not say UHT or fresh), or a tie-break rule decided between close candidates.
- **low**: an attribute that decides the label is unknown or the name is ambiguous. Always explain in COMMENT.

## 8. Worked examples

| Seed (ES) | Country | Candidates (abridged) | Answer |
|---|---|---|---|
| Pasta Espaguetis Nº 5 Barilla 500 g | FR | A: Pâtes spaghetti n°5 BARILLA 500 g, *same barcode YES* · B: Pâtes spaghetti PANZANI 500 g | A · identical · high |
| Pasta Espaguetis Nº 5 Barilla 500 g | RO | A: Paste Lungi Spaghetti N5 Barilla 500 g · B: Baneasa Spaghette 500 g | A · equivalent · high (Romania has no barcodes; same brand by rule 2) |
| Leche Entera Central Lechera Asturiana Brik 1 L | IT | A: Granarolo Latte Intero UHT 1 L · B: Alpe Verde latte intero 1 L · C: Granarolo Intero Pastorizzato 1 L | A · equivalent · medium — UHT like the seed (rule 1); B does not state its treatment |
| Agua Mineral Font Natura 15 L (= 1.5 L) | IT | all candidates are sparkling or "effervescente naturale" | none · unmatched · high — still vs sparkling is a key attribute |
| Crema de cacao con avellanas Nutella 450 g | IT | A: nutella 450 g · B: nutella 400 g · C: Nutella Donut | A · identical if same barcode YES, otherwise A · equivalent (closest size) |
| Huevos gallinas criadas en suelo Carrefour 6 ud | FR | A: Œufs de plein air COCORETTE 6 · B: Œufs plein air bio CARREFOUR BIO 15 | none · unmatched · high — only free-range/organic eggs, the seed is barn eggs |

## 9. Procedure

1. Read this codebook.
2. **Pilot**: annotate the 15 units of the sheet *pilot* alone. Then meet, compare answers, and agree on changes to the codebook. Record every change in the change log (section 10). Pilot answers are not used in the results.
3. **Main round**: annotate the 132 units of the sheet *main* alone. Do not discuss units with the other annotator until both have finished.
4. **Agreement**: the script `wrangling/05_agreement.py` computes Cohen's kappa and lists the disagreements.
5. **Adjudication**: both annotators discuss each disagreement and record one final answer. Agreed units are final as annotated.

## 10. Change log

| Date | Change | Reason |
|---|---|---|
| | | |
