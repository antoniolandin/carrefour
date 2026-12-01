import requests
import pandas as pd

BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
COUNTRIES = ["ES", "FR", "IT", "RO"]


def fetch_eurostat_jsonstat(dataset_code: str, params: dict) -> dict:
    """Query Eurostat Statistics API (JSON-stat 2.0)."""
    query_params = [("lang", "EN")]
    for key, val in params.items():
        if isinstance(val, (list, tuple)):
            for item in val:
                query_params.append((key, item))
        else:
            query_params.append((key, val))

    response = requests.get(f"{BASE_URL}/{dataset_code}", params=query_params, timeout=30)
    if not response.ok:
        print("Eurostat error detail:", response.text)
    response.raise_for_status()
    return response.json()


def jsonstat_to_dataframe(data: dict) -> pd.DataFrame:
    """Flatten a JSON-stat 2.0 cube into a tidy pandas DataFrame."""
    dim_ids = data["id"]
    dim_sizes = data["size"]
    values = data["value"]  # dict mapping stringified flat index -> float value

    # Build ordered category codes for each dimension
    dim_categories = []
    for dim in dim_ids:
        cat_index = data["dimension"][dim]["category"]["index"]
        # cat_index can be a dict {code: pos} or list of codes
        if isinstance(cat_index, dict):
            ordered_codes = [k for k, _ in sorted(cat_index.items(), key=lambda x: x[1])]
        else:
            ordered_codes = list(cat_index)
        dim_categories.append(ordered_codes)

    # Compute strides for row-major flattening
    strides = []
    stride = 1
    for sz in reversed(dim_sizes):
        strides.append(stride)
        stride *= sz
    strides = list(reversed(strides))

    rows = []
    for flat_idx_str, val in values.items():
        flat_idx = int(flat_idx_str)
        row = {}
        rem = flat_idx
        for dim, cats, st in zip(dim_ids, dim_categories, strides):
            pos = rem // st
            rem = rem % st
            row[dim] = cats[pos]
        row["value"] = val
        rows.append(row)

    return pd.DataFrame(rows)


def main():
    # 1. Equivalised net income (ilc_di03)
    # Using lastTimePeriod=5 to get the most recent available years
    income_raw = fetch_eurostat_jsonstat(
        "ilc_di03",
        {
            "geo": COUNTRIES,
            #"age": "TOTAL",
            #"sex": "T",
            "unit": ["EUR", "NAC"], # In Euros and National Coin (only relevant for Romania)
            "lastTimePeriod": "5",
        },
    )
    df_income = jsonstat_to_dataframe(income_raw)
    df_income.to_csv("eurostat_ilc_di03_es_fr_it_ro.csv", index=False)
    print(f"Saved ilc_di03 ({len(df_income)} rows)")

    # 2. Monthly HICP for Food (prc_hicp_minr, coicop=CP01)
    hicp_raw = fetch_eurostat_jsonstat(
        "prc_hicp_minr",
        {
            "geo": COUNTRIES,
            "coicop18": "CP01",
            "unit": ["I25", "RCH_A"],
            "sinceTimePeriod": "2021-01",
        },
    )
    df_hicp = jsonstat_to_dataframe(hicp_raw)
    df_hicp.to_csv("eurostat_prc_hicp_food_es_fr_it_ro.csv", index=False)
    print(f"Saved prc_hicp_minr ({len(df_hicp)} rows)")

if __name__ == "__main__":
    main()
