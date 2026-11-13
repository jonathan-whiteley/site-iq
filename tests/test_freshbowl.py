import numpy as np
import pandas as pd
import pytest

from lib.freshbowl import (
    CELL_COLUMNS, PIN_COLUMNS, STORE_COLUMNS, SALES_MAX, SALES_MIN,
    allocate_quotas, assign_sales, build_store_table, clean_place_name,
    generate_customer_pins, haversine_miles, nearest_city, parse_places, place_stores,
)


def make_cells(seed=0):
    """Two fake states: a 30x30 grid of H3-like cells around a centre each."""
    rng = np.random.default_rng(seed)
    rows = []
    for state, (lat0, lon0) in {"AA": (42.0, -71.0), "BB": (40.0, -75.0)}.items():
        for i in range(30):
            for j in range(30):
                rows.append({
                    "h3_cell_id": f"{state}-{i}-{j}",
                    "state_abbr": state,
                    "lat": lat0 + i * 0.02,
                    "lon": lon0 + j * 0.02,
                    "population": float(rng.integers(200, 5000)),
                    "target_demographic_total": float(rng.integers(20, 1500)),
                    "food_drink": float(rng.integers(0, 40)),
                    "human_activity_index": float(rng.uniform(0, 20)),
                })
    return pd.DataFrame(rows)[CELL_COLUMNS]


def min_pairwise_miles(df):
    lat, lon = df["lat"].to_numpy(), df["lon"].to_numpy()
    best = np.inf
    for i in range(len(df)):
        d = haversine_miles(lat[i], lon[i], np.delete(lat, i), np.delete(lon, i))
        best = min(best, d.min())
    return best


def test_allocate_quotas_fixed_and_proportional():
    quotas = allocate_quotas({"MA": 7.0, "NY": 20.0, "NJ": 10.0}, 40, {"MA": 5})
    assert quotas == {"MA": 5, "NY": 23, "NJ": 12}


def test_allocate_quotas_rejects_unknown_fixed_state():
    with pytest.raises(ValueError, match="ZZ"):
        allocate_quotas({"MA": 7.0}, 10, {"ZZ": 5})


def test_allocate_quotas_rejects_fixed_over_total():
    with pytest.raises(ValueError, match="exceed"):
        allocate_quotas({"MA": 7.0, "NY": 1.0}, 10, {"MA": 11})


def test_allocate_quotas_zero_population_splits_evenly():
    quotas = allocate_quotas({"A": 0.0, "B": 0.0}, 5, {})
    assert sum(quotas.values()) == 5 and sorted(quotas.values()) == [2, 3]


def test_place_stores_counts_and_spacing():
    placed = place_stores(make_cells(), {"AA": 10, "BB": 15}, seed=7)
    assert placed["state_abbr"].value_counts().to_dict() == {"BB": 15, "AA": 10}
    assert min_pairwise_miles(placed) >= 1.0
    assert list(placed.columns) == CELL_COLUMNS


def test_place_stores_is_deterministic_per_seed():
    cells = make_cells()
    a = place_stores(cells, {"AA": 8}, seed=1)
    b = place_stores(cells, {"AA": 8}, seed=1)
    c = place_stores(cells, {"AA": 8}, seed=2)
    pd.testing.assert_frame_equal(a, b)
    assert not a[["lat", "lon"]].equals(c[["lat", "lon"]])


def test_place_stores_raises_when_quota_infeasible():
    with pytest.raises(ValueError, match="AA"):
        place_stores(make_cells(), {"AA": 5000}, seed=1)


def test_place_stores_raises_for_state_without_cells():
    with pytest.raises(ValueError, match="CC"):
        place_stores(make_cells(), {"CC": 1}, seed=1)


def test_assign_sales_range_and_signal():
    placed = place_stores(make_cells(), {"AA": 60, "BB": 60}, seed=3)
    placed.loc[placed.index[0], "human_activity_index"] = np.nan
    sales = assign_sales(placed, seed=3)
    assert sales.dtype == np.int64
    assert sales.min() >= SALES_MIN and sales.max() <= SALES_MAX
    corr = np.corrcoef(np.log1p(placed["target_demographic_total"]), sales)[0, 1]
    assert corr > 0.3


@pytest.mark.parametrize("raw,expected", [
    ("Boston city", "Boston"),
    ("Abanda CDP", "Abanda"),
    ("Nantucket town", "Nantucket"),
    ("Kansas City city", "Kansas City"),
    ("Lexington-Fayette urban county", "Lexington-Fayette"),
    ("Anchorage municipality", "Anchorage"),
])
def test_clean_place_name(raw, expected):
    assert clean_place_name(raw) == expected


def test_parse_places_strips_whitespace_and_suffixes():
    raw = pd.DataFrame({
        "USPS": ["MA"], "NAME": ["Boston city"], "INTPTLAT": ["42.33 "],
        "INTPTLONG                    ": ["-71.02   "],
    })
    places = parse_places(raw)
    assert places.to_dict("records") == [{"state_abbr": "MA", "city": "Boston", "lat": 42.33, "lon": -71.02}]


def test_nearest_city_picks_closest_place_in_same_state():
    stores = pd.DataFrame({"state_abbr": ["MA", "NY"], "lat": [42.35, 40.70], "lon": [-71.06, -74.0]})
    places = pd.DataFrame({
        "state_abbr": ["MA", "MA", "NY", "NJ"],
        "city": ["Boston", "Worcester", "New York", "Jersey City"],
        "lat": [42.33, 42.27, 40.66, 40.71],
        "lon": [-71.02, -71.81, -73.94, -74.06],
    })
    assert nearest_city(stores, places).tolist() == ["Boston", "New York"]


def test_nearest_city_falls_back_to_state():
    stores = pd.DataFrame({"state_abbr": ["MA"], "lat": [42.35], "lon": [-71.06]})
    assert nearest_city(stores, None).tolist() == ["MA"]


def test_build_store_table_columns_and_names():
    placed = place_stores(make_cells(), {"AA": 3}, seed=4)
    placed["annual_sales"] = assign_sales(placed, seed=4)
    placed["city"] = ["Alpha", "Beta", "Gamma"]
    table = build_store_table(placed)
    assert list(table.columns) == STORE_COLUMNS
    assert table["store_name"].tolist() == ["FreshBowl #001", "FreshBowl #002", "FreshBowl #003"]
    assert table["address"].iloc[0] == "Alpha, AA"
    assert table["zip_code"].isna().all()


def test_generate_customer_pins_counts_and_radius():
    placed = place_stores(make_cells(), {"AA": 4, "BB": 3}, seed=5)
    placed["annual_sales"] = assign_sales(placed, seed=5)
    placed["city"] = "X"
    stores = build_store_table(placed)
    pins = generate_customer_pins(stores, "AA", per_store=25, radius_miles=1.5, seed=5)
    assert list(pins.columns) == PIN_COLUMNS
    assert len(pins) == 4 * 25
    assert pins["DeviceID"].is_unique
    merged = pins.merge(stores, left_on="Store", right_on="store_name")
    d = haversine_miles(merged["Latitude"], merged["Longitude"], merged["latitude"], merged["longitude"])
    assert (d <= 1.5 * 1.01).all()  # flat-earth offset vs haversine: <1% slack
    assert set(merged["state"]) == {"AA"}


def test_generate_customer_pins_empty_when_no_stores_in_state():
    pins = generate_customer_pins(pd.DataFrame(columns=STORE_COLUMNS), "AA")
    assert list(pins.columns) == PIN_COLUMNS and pins.empty


def test_nearest_city_does_not_mutate_stores():
    stores = pd.DataFrame({"state_abbr": ["MA", "NY"], "lat": [42.35, 40.70], "lon": [-71.06, -74.0]})
    places = pd.DataFrame({
        "state_abbr": ["MA", "NY"], "city": ["Boston", "New York"],
        "lat": [42.33, 40.66], "lon": [-71.02, -73.94],
    })
    nearest_city(stores, places)
    assert stores["state_abbr"].tolist() == ["MA", "NY"]


def test_place_stores_ignores_input_row_order():
    """Spark returns cells in no fixed order; the same seed must still give the same network."""
    cells = make_cells()
    shuffled = cells.sample(frac=1.0, random_state=99).reset_index(drop=True)
    a = place_stores(cells, {"AA": 8, "BB": 5}, seed=11)
    b = place_stores(shuffled, {"AA": 8, "BB": 5}, seed=11)
    pd.testing.assert_frame_equal(a, b)
