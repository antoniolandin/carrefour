"""Monthly food-price trends on a common 2024-average=100 reference.

Run after step 08: python3 wrangling/11_inflation_trends.py
Uses the saved Eurostat snapshot and the same period-selection rule as step 08.
Missing or estimated intermediate observations produce gaps, never filled values.
"""
import csv
import hashlib
import json
import math
from datetime import datetime
from importlib import import_module

from config import DATA, INCOME_REFERENCE_YEAR, ROOT

inflation = import_module("08_inflation")
COUNTRIES = inflation.COUNTRIES
NAMES = dict(es="Spain", fr="France", it="Italy", ro="Romania")
FIELDS = ["country", "month", "source_index", "source_index_reference", "source_flag", "plot_status",
          "reference_year", "reference_year_mean_source_index", "normalised_index",
          "change_from_reference_average_pct", "selected_target_month", "is_target_month"]


def months_between(start, end):
    first = int(start[:4])*12 + int(start[5:])-1
    last = int(end[:4])*12 + int(end[5:])-1
    return [f"{n//12:04d}-{n%12+1:02d}" for n in range(first,last+1)]


def build(data):
    target, factors = inflation.hicp_factors(data)
    months = months_between(f"{INCOME_REFERENCE_YEAR}-01", target)
    geos = data["dimension"]["geo"]["category"]["index"]
    times = data["dimension"]["time"]["category"]["index"]
    rows = []
    for c in COUNTRIES:
        for month in months:
            key = str(geos[c.upper()]*len(times)+times[month]) if month in times else None
            value = data["value"].get(key) if key is not None else None
            flag = data.get("status",{}).get(key,"") if key is not None else ""
            status = "observed"
            if value is None:
                status = "missing"
            elif any(x in flag for x in ("e","f","p")):
                status = "excluded_estimated_forecast_or_provisional"
            elif not math.isfinite(float(value)) or float(value) <= 0:
                raise ValueError(f"Invalid HICP observation for {c}/{month}")
            normalised = 100*float(value)/factors[c]["base"] if status == "observed" else ""
            rows.append(dict(country=c, month=month, source_index=value if value is not None else "",
                             source_index_reference="2025=100", source_flag=flag, plot_status=status,
                             reference_year=INCOME_REFERENCE_YEAR,
                             reference_year_mean_source_index=factors[c]["base"], normalised_index=normalised,
                             change_from_reference_average_pct=normalised-100 if normalised != "" else "",
                             selected_target_month=target, is_target_month="yes" if month == target else "no"))
    return rows, target


def plot(rows, target, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MultipleLocator

    observed = [r["normalised_index"] for r in rows if r["normalised_index"] != ""]
    bottom, top = 5*math.floor(min(observed)/5), 5*math.ceil(max(observed)/5)
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":10})
    fig, axes = plt.subplots(2,2,figsize=(9.6,6.8),sharex=True,sharey=True)
    for ax,c in zip(axes.flat,COUNTRIES):
        series = [r for r in rows if r["country"] == c]
        dates = [datetime.strptime(r["month"],"%Y-%m") for r in series]
        values = [r["normalised_index"] if r["normalised_index"] != "" else float("nan") for r in series]
        ax.axvspan(datetime(INCOME_REFERENCE_YEAR,1,1), datetime(INCOME_REFERENCE_YEAR+1,1,1),
                   color="#f0f0f0", zorder=0)
        ax.axhline(100,color="#777777",linewidth=.9,linestyle="--",zorder=1)
        ax.plot(dates,values,color="#4477AA",linewidth=1.6,marker="o",markersize=2.8,zorder=3)
        end = series[-1]
        ax.scatter(dates[-1],end["normalised_index"],s=22,color="#4477AA",zorder=4)
        ax.annotate(f"{end['normalised_index']:.2f}  ({end['change_from_reference_average_pct']:+.2f}%)",
                    xy=(dates[-1],end["normalised_index"]),xytext=(-5,10),textcoords="offset points",
                    ha="right",fontsize=9,color="#24466b",fontweight="bold",
                    bbox=dict(facecolor="white",edgecolor="none",alpha=.85,pad=1))
        ax.set_title(NAMES[c],loc="left",fontsize=12,pad=9)
        ax.set_ylim(bottom,top)
        ax.set_xlim(dates[0],dates[-1])
        ax.yaxis.set_major_locator(MultipleLocator(5))
        ticks = [datetime(INCOME_REFERENCE_YEAR,1,1),datetime(INCOME_REFERENCE_YEAR+1,1,1),
                 datetime(INCOME_REFERENCE_YEAR+2,1,1),dates[-1]]
        ax.set_xticks(ticks,[d.strftime("%b %Y") for d in ticks],fontsize=8)
        ax.grid(axis="y",color="#dddddd",linewidth=.6)
        ax.set_axisbelow(True)
        ax.spines[["top","right"]].set_visible(False)
        ax.tick_params(axis="y",labelsize=9)
    target_label=datetime.strptime(target,"%Y-%m").strftime("%B %Y")
    fig.suptitle(f"Food and non-alcoholic beverage price trends: January {INCOME_REFERENCE_YEAR} - {target_label}",x=.5,y=.985,ha="center",fontsize=14,fontweight="bold")
    fig.text(.012,.55,"Price index (each country's 2024 average = 100)",rotation=90,va="center",fontsize=10)
    fig.text(.025,.025,"Dots are monthly HICP observations; straight segments connect consecutive observations. No smoothing or filled gaps.\n"
             "Grey shading: 2024 reference year. Dashed line: its average (100), not the January 2024 value. Endpoint labels are relative to that average.\n"
             f"Source: Eurostat food/non-alcoholic beverages HICP, saved 16 Dec 2026. Target: {target}. National category index, not Carrefour product histories.",
             fontsize=7,color="#444444")
    fig.tight_layout(rect=(.035,.13,1,.95),h_pad=2,w_pad=2)
    for ext in ("png","pdf"):
        fig.savefig(path.with_suffix(f".{ext}"),dpi=220)
    plt.close(fig)


def main():
    source = DATA/"external"/"hicp_food_2024_2026.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    rows, target = build(data)
    provenance = json.loads((DATA/"external"/"inflation_provenance.json").read_text(encoding="utf-8"))
    saved=next(s for s in provenance["sources"] if s["file"]==str(source.relative_to(ROOT)))
    if hashlib.sha256(source.read_bytes()).hexdigest()!=saved["sha256"]:
        raise ValueError("HICP snapshot changed; regenerate step 08 before plotting trends")
    if target != provenance["selected_month"]:
        raise ValueError("Source target changed; regenerate step 08 to align the trend and benchmark")
    with (DATA/"11_inflation_trends.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,FIELDS,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    path = ROOT/"report"/"figures"/"inflation_trends"
    path.parent.mkdir(exist_ok=True)
    plot(rows,target,path)
    print(f"{len(rows)} monthly rows, target {target}; {sum(r['plot_status'] != 'observed' for r in rows)} unplotted observations")
    for r in rows:
        if r["is_target_month"] == "yes":
            print(f"{NAMES[r['country']]}: {r['normalised_index']:.2f}, change {r['change_from_reference_average_pct']:+.2f}% versus the 2024 average")


if __name__ == "__main__":
    main()
