"""Synthetic FreshBowl store network for Site-IQ.

Pure pandas/numpy so it can be unit-tested off-cluster. The bronze notebook
`generate_freshbowl_stores` feeds it populated CARTO H3 cells and writes the results.
Every store, sale and customer pin produced here is synthetic.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE_LAT = 69.0

CELL_COLUMNS = [
    "h3_cell_id", "state_abbr", "lat", "lon", "population",
    "target_demographic_total", "food_drink", "human_activity_index",
]
STORE_COLUMNS = [
    "location_id", "store_name", "latitude", "longitude", "address",
    "city", "state", "zip_code", "annual_sales",
]
PIN_COLUMNS = ["DeviceID", "Latitude", "Longitude", "Store"]
STORE_SCHEMA = (
    "location_id INT, store_name STRING, latitude DOUBLE, longitude DOUBLE, address STRING, "
    "city STRING, state STRING, zip_code STRING, annual_sales BIGINT"
)
PIN_SCHEMA = "DeviceID STRING, Latitude DOUBLE, Longitude DOUBLE, Store STRING"

SALES_BASE = 650_000
SALES_MIN = 300_000
SALES_MAX = 1_200_000

GAZETTEER_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"
    "2024_Gazetteer/2024_Gaz_place_national.zip"
)
_PLACE_SUFFIX = re.compile(
    r"\s+(city and borough|urban county|municipality|borough|village|township|town|city|CDP)$",
    re.IGNORECASE,
)


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles; works on scalars or numpy arrays."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


def _random_offset(rng, lat, radius_miles):
    """Uniform random point within radius_miles of (lat, ·), as (dlat, dlon) in degrees."""
    r = radius_miles * np.sqrt(rng.random())
    theta = rng.uniform(0, 2 * np.pi)
    dlat = r * np.cos(theta) / MILES_PER_DEGREE_LAT
    dlon = r * np.sin(theta) / (MILES_PER_DEGREE_LAT * np.cos(np.radians(lat)))
    return dlat, dlon


def allocate_quotas(pop_by_state: dict[str, float], total: int, fixed: dict[str, int]) -> dict[str, int]:
    """Stores per state: fixed counts first, the rest by population (largest remainder)."""
    unknown = sorted(set(fixed) - set(pop_by_state))
    if unknown:
        raise ValueError(f"Fixed store counts for states with no cells: {unknown}")
    quotas = {s: int(n) for s, n in fixed.items()}
    remaining = total - sum(quotas.values())
    if remaining < 0:
        raise ValueError(f"Fixed store counts ({sum(quotas.values())}) exceed store_count ({total})")
    rest = {s: max(float(p), 0.0) for s, p in pop_by_state.items() if s not in quotas}
    if not rest:
        return quotas
    pop_total = sum(rest.values())
    if pop_total > 0:
        shares = {s: remaining * p / pop_total for s, p in rest.items()}
    else:
        shares = {s: remaining / len(rest) for s in rest}
    floors = {s: int(np.floor(v)) for s, v in shares.items()}
    leftover = remaining - sum(floors.values())
    for s in sorted(shares, key=lambda s: (shares[s] - floors[s], s), reverse=True)[:leftover]:
        floors[s] += 1
    quotas.update(floors)
    return quotas


def place_stores(
    cells: pd.DataFrame,
    quotas: dict[str, int],
    min_spacing_miles: float = 1.0,
    jitter_miles: float = 0.15,
    seed: int = 42,
) -> pd.DataFrame:
    """Population-weighted store sites, at least min_spacing_miles apart."""
    rng = np.random.default_rng(seed)
    picked, acc_lat, acc_lon = [], [], []
    for state in sorted(quotas):
        need = int(quotas[state])
        if need <= 0:
            continue
        # Sort so the result depends only on the seed, not on the order Spark returned the cells in
        pool = (
            cells[(cells["state_abbr"] == state) & (cells["population"] > 0)]
            .sort_values("h3_cell_id", kind="mergesort")
            .reset_index(drop=True)
        )
        if pool.empty:
            raise ValueError(f"No populated cells for state {state}")
        # Weighted order without replacement (Efraimidis-Spirakis keys).
        keys = np.log(rng.random(len(pool))) / pool["population"].to_numpy(dtype=float)
        got = 0
        for i in np.argsort(-keys):
            row = pool.iloc[i]
            dlat, dlon = _random_offset(rng, row["lat"], jitter_miles)
            lat, lon = row["lat"] + dlat, row["lon"] + dlon
            if acc_lat and haversine_miles(lat, lon, np.array(acc_lat), np.array(acc_lon)).min() < min_spacing_miles:
                continue
            acc_lat.append(lat)
            acc_lon.append(lon)
            picked.append({**row.to_dict(), "lat": lat, "lon": lon})
            got += 1
            if got == need:
                break
        if got < need:
            raise ValueError(
                f"State {state}: placed only {got} of {need} stores at {min_spacing_miles} mi spacing"
            )
    return pd.DataFrame(picked, columns=CELL_COLUMNS).reset_index(drop=True)


def _zscore_log(values) -> np.ndarray:
    x = np.log1p(np.nan_to_num(np.asarray(values, dtype=float), nan=0.0).clip(min=0))
    sd = x.std()
    return (x - x.mean()) / sd if sd > 0 else np.zeros_like(x)


def assign_sales(stores: pd.DataFrame, seed: int = 42) -> np.ndarray:
    """Annual sales driven by the same CARTO features the model trains on, plus noise."""
    rng = np.random.default_rng(seed + 1)
    score = (
        0.5 * _zscore_log(stores["target_demographic_total"])
        + 0.3 * _zscore_log(stores["food_drink"])
        + 0.2 * _zscore_log(stores["human_activity_index"])
    )
    sales = SALES_BASE * np.exp(0.25 * score) * rng.lognormal(0.0, 0.12, len(stores))
    return np.clip(np.round(sales, -2), SALES_MIN, SALES_MAX).astype(np.int64)


def clean_place_name(name: str) -> str:
    """'Boston city' -> 'Boston'; 'Abanda CDP' -> 'Abanda'."""
    return _PLACE_SUFFIX.sub("", str(name).strip())


def parse_places(raw: pd.DataFrame) -> pd.DataFrame:
    """Census Gazetteer places file -> state_abbr, city, lat, lon."""
    raw = raw.rename(columns=lambda c: str(c).strip())
    return pd.DataFrame({
        "state_abbr": raw["USPS"].astype(str).str.strip(),
        "city": raw["NAME"].astype(str).map(clean_place_name),
        "lat": pd.to_numeric(raw["INTPTLAT"].astype(str).str.strip()),
        "lon": pd.to_numeric(raw["INTPTLONG"].astype(str).str.strip()),
    })


def load_places(url: str = GAZETTEER_URL) -> pd.DataFrame | None:
    """Download the Census Gazetteer places file; None if unreachable."""
    try:
        raw = pd.read_csv(url, sep="\t", dtype=str, compression="zip")
    except Exception as exc:  # no egress, census.gov down, format change
        print(f"Gazetteer download failed ({exc}); city names fall back to the state")
        return None
    return parse_places(raw)


def nearest_city(stores: pd.DataFrame, places: pd.DataFrame | None) -> pd.Series:
    """Nearest Gazetteer place in the same state; the state abbreviation if none."""
    # copy=True: on pandas 2.x to_numpy() can return a view, and writing cities would overwrite state_abbr
    cities = pd.Series(stores["state_abbr"].to_numpy(copy=True), index=stores.index, dtype=object)
    if places is None or places.empty:
        return cities
    for state, idx in stores.groupby("state_abbr").groups.items():
        pool = places[places["state_abbr"] == state]
        if pool.empty:
            continue
        plat, plon = pool["lat"].to_numpy(), pool["lon"].to_numpy()
        for i in idx:
            d = haversine_miles(stores.at[i, "lat"], stores.at[i, "lon"], plat, plon)
            cities.at[i] = pool["city"].iloc[int(np.argmin(d))]
    return cities


def build_store_table(placed: pd.DataFrame) -> pd.DataFrame:
    """Shape placed stores into the columns ingest_current_stores expects."""
    ids = np.arange(1, len(placed) + 1)
    return pd.DataFrame({
        "location_id": ids.astype(np.int32),
        "store_name": [f"FreshBowl #{i:03d}" for i in ids],
        "latitude": placed["lat"].to_numpy(dtype=float),
        "longitude": placed["lon"].to_numpy(dtype=float),
        "address": (placed["city"].astype(str) + ", " + placed["state_abbr"].astype(str)).to_numpy(),
        "city": placed["city"].to_numpy(),
        "state": placed["state_abbr"].to_numpy(),
        "zip_code": [None] * len(placed),
        "annual_sales": placed["annual_sales"].to_numpy(dtype=np.int64),
    })[STORE_COLUMNS]


def generate_customer_pins(
    stores: pd.DataFrame,
    state: str,
    per_store: int = 25,
    radius_miles: float = 1.5,
    seed: int = 42,
) -> pd.DataFrame:
    """Synthetic customer device pins around each store in `state`."""
    rng = np.random.default_rng(seed + 2)
    rows = []
    for s in stores[stores["state"] == state].itertuples(index=False):
        for _ in range(per_store):
            dlat, dlon = _random_offset(rng, s.latitude, radius_miles)
            device_id = f"FB-{int(rng.integers(0, 16**10)):010x}"
            rows.append((device_id, s.latitude + dlat, s.longitude + dlon, s.store_name))
    return pd.DataFrame(rows, columns=PIN_COLUMNS)
