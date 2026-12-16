"""Estimate fixed-basket costs at 2020–2025 annual food-price levels.

2026 is the observed November price proxy, anchored to October food HICP;
it is not a full-year mean. Earlier years are estimates, not collected prices.
Run offline after 07 and 08. EUR display holds collection-date FX fixed.
"""
import csv
import hashlib
import json
import math
from importlib import import_module
from config import DATA, ROOT

inflation = import_module('08_inflation')
SOURCE = DATA/'external'/'hicp_food_2020_2026.json'


def build(data, summaries):
    target, _ = inflation.hicp_factors(data)
    geos = data['dimension']['geo']['category']['index']
    times = data['dimension']['time']['category']['index']
    def value(c, month):
        if month not in times:
            raise ValueError(f'Missing month {month}')
        key = str(geos[c.upper()]*len(times)+times[month])
        val = data['value'].get(key)
        flag = data.get('status',{}).get(key,'')
        if val is None or not math.isfinite(float(val)) or val <= 0 or any(f in flag for f in 'efp'):
            raise ValueError(f'No valid observed food index for {c}/{month}')
        return float(val)
    rows=[]
    for r in summaries:
        c=r['country']; anchor=value(c,target); cost=float(r['weekly_cost_eur'])
        if int(r['lines_in_common_basket']) != 15:
            raise ValueError('History requires the same 15-item comparison')
        for year in range(2020,2027):
            index=math.fsum(value(c,f'{year}-{m:02}') for m in range(1,13))/12 if year<2026 else anchor
            rows.append(dict(country=c,basket=r['basket'],year=year,common_items=15,
                status='estimated_annual_food_price_level' if year<2026 else 'observed_price_collection_proxy',
                index_period=f'{year} annual average' if year<2026 else target,
                food_index=index,anchor_month=target,anchor_food_index=anchor,
                observed_2026_weekly_eur=cost,weekly_cost_eur=cost*index/anchor,
                currency_basis='EUR; Romanian collection-date FX held fixed across years',
                interpretation='Fixed 2026 products and quantities; earlier costs estimated using national food HICP; no historical SKU observations'))
    return rows,target


def plot(rows,target):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    names=dict(es='Spain',fr='France',it='Italy',ro='Romania')
    colours=dict(es='#4477AA',fr='#EE6677',it='#228833',ro='#AA3377')
    fig,axes=plt.subplots(1,2,figsize=(10,5),sharey=True)
    for ax,basket in zip(axes,('economy','brand')):
        for c in inflation.COUNTRIES:
            series=[r for r in rows if r['country']==c and r['basket']==basket]
            xs=[r['year'] for r in series];ys=[r['weekly_cost_eur'] for r in series]
            ax.plot(xs,ys,linestyle='--',linewidth=1.5,color=colours[c],label=names[c])
            ax.scatter(xs[:-1],ys[:-1],s=28,facecolors='white',edgecolors=colours[c],zorder=3)
            ax.scatter(xs[-1],ys[-1],s=42,color=colours[c],zorder=4)
        ax.set_title(f'{basket.capitalize()} profile',fontweight='bold',pad=10)
        ax.set_xticks(range(2020,2027));ax.set_xlim(2019.8,2026.25)
        ax.set_ylim(bottom=0);ax.grid(axis='y',alpha=.2);ax.spines[['top','right']].set_visible(False)
        ax.set_xlabel('2020–2025 annual price levels; 2026 collection anchor',fontsize=8)
    axes[0].set_ylim(0, max(r['weekly_cost_eur'] for r in rows)*1.12)
    axes[0].set_ylabel('Weekly-equivalent basket cost (EUR)')
    fig.suptitle('Fixed-basket cost estimates at 2020–2026 food-price levels',fontweight='bold',fontsize=14,y=.98)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.5,.91),ncol=4,frameon=False)
    fig.text(.025,.055,'Hollow points: estimates using annual-average national food HICP. Filled points: collected November 2026 price proxies.\n'
             f'Dashed lines guide the eye, not observed historical prices. 2026 is not an annual mean; HICP anchor: {target}.\n'
             'Same 15 products/categories and revised quantities; Romanian exchange rate held fixed. No income estimates for earlier years.',fontsize=8)
    fig.tight_layout(rect=(0,.19,1,.84))
    for ext in ('png','pdf'):
        fig.savefig(ROOT/'report'/'figures'/f'basket_history.{ext}',dpi=220)
    plt.close(fig)


def main():
    data=json.loads(SOURCE.read_text())
    summaries=inflation.read_csv(DATA/'07_same_items_summary.csv')
    lines=inflation.read_csv(DATA/'07_same_items_lines.csv')
    for r in summaries:
        r['weekly_cost_eur']=math.fsum(float(x['unit_price_eur'])*float(x['weekly_qty']) for x in lines
            if x['country']==r['country'] and x['basket']==r['basket'] and x['in_common_basket']=='yes')
    rows,target=build(data,summaries)
    current=json.loads(inflation.HICP_PATH.read_text())
    # The extended source must agree with the snapshot used for the income adjustment.
    old_target,old_factors=inflation.hicp_factors(current)
    new_target,new_factors=inflation.hicp_factors(data)
    if old_target!=new_target or old_factors!=new_factors:
        raise ValueError('Extended snapshot differs from step 08; align sources before publishing')
    with (DATA/'12_basket_history.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
    manifest=dict(retrieved_date='2026-12-16',source_file=str(SOURCE.relative_to(ROOT)),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        url='https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr?lang=EN&freq=M&coicop18=CP01&unit=I25&geo=ES&geo=FR&geo=IT&geo=RO&sinceTimePeriod=2020-01&untilTimePeriod=2026-11',
        anchor_month=target,formula='2026 observed weekly cost * annual-average food HICP in year y / anchor food HICP; 2026 point is observed proxy, not annual mean',
        limitations=['National category proxy, not historical product observations','Fixed 2026 composition and quantities','Collection-date Romanian FX held fixed, not historical euro expenditure','Earlier years do not have associated income estimates'])
    (DATA/'external'/'basket_history_provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
    plot(rows,target)
    for r in rows:
        if r['year'] in (2020,2026):print(r['basket'],r['country'],r['year'],round(r['weekly_cost_eur'],2))
    print(f'{len(rows)} rows; anchor {target}; estimates 2020–2025, observed proxy 2026')


if __name__=='__main__':
    main()
