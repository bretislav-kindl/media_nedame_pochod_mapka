"""
Distance module — computes the perpendicular distance from each green city
to the road path LineString, using a metric CRS for accuracy.

Projection used: EPSG:32633 (UTM Zone 33N) — suitable for Czech Republic.
Distances are returned in kilometres, rounded to 2 decimal places.
"""
import pandas as pd
from pyproj import Transformer
from shapely.geometry import LineString, Point

# always_xy=True: inputs are always (lon, lat), outputs are (easting, northing)
_T = Transformer.from_crs("EPSG:4326", "EPSG:32633", always_xy=True)


def _project(lon: float, lat: float) -> tuple[float, float]:
    """Project WGS84 (lon, lat) → UTM Zone 33N (easting, northing) in metres."""
    return _T.transform(lon, lat)


def compute_distances(
    green_df: pd.DataFrame,
    road_path: list[tuple[float, float]],
) -> pd.DataFrame:
    """
    For every green city, compute the shortest (perpendicular) distance in km
    to the road path.

    Parameters
    ----------
    green_df  : DataFrame with columns City, lat, lon.
    road_path : List of (lat, lon) waypoints from routing.get_road_path().

    Returns
    -------
    Copy of green_df with added column 'Distance_km', sorted ascending by distance.
    """
    if len(road_path) < 2:
        raise ValueError("road_path must contain at least 2 points to form a LineString.")

    # Build projected LineString — road_path is [(lat, lon), ...]
    projected_path = [_project(lon, lat) for lat, lon in road_path]
    line = LineString(projected_path)

    distances: list[float] = []
    for row in green_df.itertuples():
        pt = Point(_project(row.lon, row.lat))
        dist_km = round(line.distance(pt) / 1000.0, 2)
        distances.append(dist_km)

    result = green_df.copy()
    result["Distance_km"] = distances
    result = result.sort_values("Distance_km").reset_index(drop=True)
    return result
