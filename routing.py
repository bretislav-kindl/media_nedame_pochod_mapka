"""
Routing module — fetches a road-following path through red cities via OSRM.

Uses the free public OSRM API (no API key required).
Cities are visited in the order they appear in the DataFrame (Excel order).
"""
import requests
import pandas as pd

OSRM_BASE = "http://router.project-osrm.org/route/v1/driving"


def get_road_path(red_df: pd.DataFrame) -> list[tuple[float, float]] | None:
    """
    Call OSRM to get a road-following route through all red cities in order.

    Parameters
    ----------
    red_df : DataFrame with columns City, lat, lon — in desired visit order.

    Returns
    -------
    List of (lat, lon) waypoints representing the full road path,
    or None if the API call fails or fewer than 2 cities are provided.
    """
    if len(red_df) < 2:
        print("Routing skipped: need at least 2 red cities.")
        return None

    # OSRM expects coordinates as lon,lat pairs
    coords_str = ";".join(f"{row.lon},{row.lat}" for row in red_df.itertuples())
    url = f"{OSRM_BASE}/{coords_str}"

    print(f"\nRequesting road route for {len(red_df)} stops from OSRM…")
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        print(f"  ✗  OSRM request failed: {exc}")
        return None

    if data.get("code") != "Ok":
        print(f"  ✗  OSRM returned error: {data.get('code')} — {data.get('message', '')}")
        return None

    # GeoJSON geometry coordinates are [lon, lat]; convert to (lat, lon) for Folium
    raw_coords = data["routes"][0]["geometry"]["coordinates"]
    path = [(lat, lon) for lon, lat in raw_coords]

    distance_km = round(data["routes"][0]["distance"] / 1000, 1)
    print(f"  ✓  Road path loaded: {len(path)} waypoints, total distance ≈ {distance_km} km")
    return path
