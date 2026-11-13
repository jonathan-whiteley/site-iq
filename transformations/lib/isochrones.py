"""Fallback trade areas when the Valhalla routing server can't answer."""
import numpy as np

MILES_PER_DEGREE_LAT = 69.0


def circle_wkt(lat: float, lon: float, radius_miles: float = 1.5, points: int = 32) -> str:
    """Closed WKT polygon approximating a circle of radius_miles around (lat, lon)."""
    theta = np.linspace(0, 2 * np.pi, points, endpoint=False)
    dlat = radius_miles * np.cos(theta) / MILES_PER_DEGREE_LAT
    dlon = radius_miles * np.sin(theta) / (MILES_PER_DEGREE_LAT * np.cos(np.radians(lat)))
    ring = [f"{lon + x:.6f} {lat + y:.6f}" for x, y in zip(dlon, dlat)]
    ring.append(ring[0])
    return f"POLYGON (({', '.join(ring)}))"
