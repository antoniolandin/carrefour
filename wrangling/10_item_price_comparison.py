"""Item-level unit-price gaps on the same-item basket, without mixing units.

Run after step 07: python3 wrangling/10_item_price_comparison.py
For each item AND profile, reference = geometric mean of the four countries'
EUR/kg, EUR/l or EUR/unit prices. Cells show 100*(price/reference - 1).
The reference and colour scale are explicit; no prices or matches are changed.
"""
import csv
import math
from collections import defaultdict

from config import BASKET, DATA, ROOT

COUNTRIES = ("es", "fr", "it", "ro")
NAMES = dict(es="Spain", fr="France", it="Italy", ro="Romania")
LABELS = {r["item"]: r["item"].replace("_", " ").capitalize() for r in BASKET}
LABELS.update(tuna_in_oil="Tuna in olive oil", butter="Unsalted butter", potato="Potatoes",
              apple="Apples", coca_cola="Coca-Cola")
FIELDS = ["basket", "basket_id", "basket_item", "country", "profile", "product_name", "match_label",
          "label_source", "unit_price_eur", "qty_basis", "reference_price_eur", "price_relative",
          "difference_pct", "weekly_qty", "weekly_cost_eur", "reference_method"]
EXTREME_FIELDS = ["basket", "basket_item", "qty_basis", "reference_price_eur", "lowest_price_country",
                  "lowest_unit_price_eur", "highest_price_country", "highest_unit_price_eur",
                  "highest_vs_lowest_pct"]


def build(lines):
    groups = defaultdict(list)
    known_items = {r["item"] for r in BASKET}
    for r in lines:
        if r["in_common_basket"] == "yes":
            if r["basket_item"] not in known_items:
                raise ValueError("Unknown basket item")
            groups[r["basket"], r["basket_item"]].append(r)
    items = {b: {i for basket,i in groups if basket == b} for b in ("economy", "brand")}
    if not items["economy"] or items["economy"] != items["brand"] or any(b not in items for b,i in groups):
        raise ValueError("Both profiles must include the same non-empty set of items")
    output, extremes = [], []
    for (basket, item), rows in groups.items():
        if len(rows) != 4 or {r["country"] for r in rows} != set(COUNTRIES):
            raise ValueError(f"Expected four unique country prices for {basket}/{item}")
        if len({r["qty_basis"] for r in rows}) != 1 or rows[0]["qty_basis"] not in ("kg", "l", "unit"):
            raise ValueError(f"Incompatible unit bases for {basket}/{item}")
        if len({float(r["weekly_qty"]) for r in rows}) != 1:
            raise ValueError("Country quantities differ; regenerate step 07")
        prices = {r["country"]:float(r["unit_price_eur"]) for r in rows}
        if any(not math.isfinite(p) or p <= 0 for p in prices.values()) or any(r["status"] != "ok" for r in rows):
            raise ValueError(f"Non-comparable or invalid price for {basket}/{item}")
        reference = math.exp(math.fsum(math.log(p) for p in prices.values())/4)
        for r in rows:
            relative = prices[r["country"]]/reference
            output.append(dict(basket=basket, basket_id=r["basket_id"], basket_item=item,
                               country=r["country"], profile=r["profile"], product_name=r["product_name"],
                               match_label=r["match_label"], label_source=r["label_source"],
                               unit_price_eur=prices[r["country"]], qty_basis=r["qty_basis"],
                               reference_price_eur=reference, price_relative=relative,
                               difference_pct=100*(relative-1), weekly_qty=r["weekly_qty"],
                               weekly_cost_eur=r["weekly_cost_eur"],
                               reference_method="Geometric mean of four country unit prices for the same item and profile"))
        low, high = min(prices.values()), max(prices.values())
        extremes.append(dict(basket=basket, basket_item=item, qty_basis=rows[0]["qty_basis"],
                             reference_price_eur=reference,
                             lowest_price_country=",".join(c for c in COUNTRIES if prices[c] == low),
                             lowest_unit_price_eur=low,
                             highest_price_country=",".join(c for c in COUNTRIES if prices[c] == high),
                             highest_unit_price_eur=high, highest_vs_lowest_pct=100*(high/low-1)))
    output.sort(key=lambda r:(r["basket"] != "economy", int(r["basket_id"]), COUNTRIES.index(r["country"])))
    return output, extremes


def plot(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm
    items = [r["item"] for r in BASKET if any(x["basket_item"] == r["item"] for x in rows)]
    limit = max(10, 10*math.ceil(max(abs(r["difference_pct"]) for r in rows)/10))
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit)
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":10})
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 7.5))
    for ax,basket in zip(axes,("economy","brand")):
        lookup = {(r["basket_item"],r["country"]):r["difference_pct"] for r in rows if r["basket"]==basket}
        values = [[lookup[item,c] for c in COUNTRIES] for item in items]
        colour = ax.imshow(values,cmap="RdBu_r",norm=norm,aspect="auto",interpolation="nearest")
        ax.set_title(f"{basket.capitalize()} profile", loc="left", fontsize=12,pad=14)
        ax.set_xticks(range(4),[NAMES[c] for c in COUNTRIES],fontsize=9)
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(items)),[LABELS[i] for i in items],fontsize=10)
        ax.tick_params(axis="both",which="both",length=0,pad=7)
        ax.set_xticks([i-.5 for i in range(5)],minor=True)
        ax.set_yticks([i-.5 for i in range(len(items)+1)],minor=True)
        ax.grid(which="minor",color="white",linewidth=1.5)
        for spine in ax.spines.values():
            spine.set_visible(False)
        for y,item in enumerate(items):
            for x,c in enumerate(COUNTRIES):
                gap=lookup[item,c]
                label="0%" if abs(gap)<.5 else f"{gap:+.0f}%"
                ax.text(x,y,label,ha="center",va="center",fontsize=9,
                        color="white" if abs(gap)>.6*limit else "#222222")
    fig.suptitle("Where are individual basket items more or less expensive?",x=.5,ha="center",fontweight="bold",y=.985,fontsize=14)
    fig.tight_layout(rect=(0,.19,1,.92),w_pad=3)
    bar_ax=fig.add_axes([.25,.115,.5,.023])
    bar=fig.colorbar(colour,cax=bar_ax,orientation="horizontal")
    ticks=[-limit,-2*limit/3,-limit/3,0,limit/3,2*limit/3,limit]
    bar.set_ticks(ticks,labels=[f"{v:+.0f}%" if v else "0%" for v in ticks])
    bar.ax.tick_params(labelsize=8)
    bar.set_label("Difference from the item's four-country reference price",fontsize=9,labelpad=5)
    fig.text(.02,.015,f"Same {len(items)} items in both profiles. Reference = geometric mean, calculated separately for each item and profile.\n"
             "Blue: below reference. Red: above reference. Same colour scale in both panels; cells show rounded percentages.\n"
             "Unit prices in EUR/kg, EUR/l or EUR/unit are compared only within an item. November 2026 price proxies; selected matched products.",
             fontsize=8,color="#444444")
    for ext in ("png","pdf"):
        fig.savefig(path.with_suffix(f".{ext}"),dpi=220)
    plt.close(fig)


def write(path,rows,fields):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    with (DATA/"07_same_items_lines.csv").open(encoding="utf-8-sig",newline="") as f:
        lines=list(csv.DictReader(f))
    rows, extremes=build(lines)
    write(DATA/"10_item_price_comparison.csv",rows,FIELDS)
    write(DATA/"10_item_price_ranges.csv",extremes,EXTREME_FIELDS)
    path=ROOT/"report"/"figures"/"item_price_comparison"
    path.parent.mkdir(exist_ok=True)
    plot(rows,path)
    print(f"{len(rows)} price cells; {len(extremes)} item-profile references; {len(extremes)//2} items per profile")
    for name,r in (("Largest above-reference gap",max(rows,key=lambda r:r["difference_pct"])),
                   ("Largest below-reference gap",min(rows,key=lambda r:r["difference_pct"]))):
        print(f"{name}: {r['basket']} / {r['basket_item']} / {r['country']}: "
              f"{r['difference_pct']:+.2f}% (price {r['unit_price_eur']:.4f}, reference {r['reference_price_eur']:.4f} EUR/{r['qty_basis']})")


if __name__=="__main__":
    main()
