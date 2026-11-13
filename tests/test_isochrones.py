import re

from lib.freshbowl import haversine_miles
from lib.isochrones import circle_wkt


def test_circle_wkt_is_closed_polygon_at_radius():
    wkt = circle_wkt(42.36, -71.06, radius_miles=1.5, points=32)
    assert wkt.startswith("POLYGON ((") and wkt.endswith("))")
    coords = [tuple(map(float, p.split())) for p in re.findall(r"-?\d+\.\d+ -?\d+\.\d+", wkt)]
    assert len(coords) == 33 and coords[0] == coords[-1]  # closed ring
    for lon, lat in coords:
        assert abs(haversine_miles(42.36, -71.06, lat, lon) - 1.5) < 0.02
