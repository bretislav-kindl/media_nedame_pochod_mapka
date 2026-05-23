"""
Geocoding module — converts city names to (lat, lon) using Nominatim.

Results are cached in geocache.json so Nominatim is only called once per city.
Any city that cannot be geocoded is returned in the `failed` list and is NOT
silently skipped — the caller must surface this to the user.
"""
import json
import time
from pathlib import Path

import pandas as pd
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

CACHE_FILE = Path(__file__).parent / "geocache.json"
_geolocator = Nominatim(user_agent="media_nedame_pochod_v1")


# ── Cache helpers ─────────────────────────────────────────────────────────────

def _load_cache() -> dict:
    if CACHE_FILE.exists():
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict) -> None:
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


# ── Core geocoder ─────────────────────────────────────────────────────────────

def geocode_city(city: str, cache: dict) -> tuple | None:
    """
    Return (lat, lon) for a city, or None if geocoding fails.
    Results are read from / written to `cache` dict (and persisted to disk).
    """
    if city in cache:
        entry = cache[city]
        return (entry["lat"], entry["lon"]) if entry else None

    # First attempt: city + country
    time.sleep(1.1)  # Nominatim rate limit: max 1 req/sec
    location = None
    try:
        location = _geolocator.geocode(f"{city}, Česká republika", timeout=10)
    except (GeocoderTimedOut, GeocoderServiceError) as exc:
        print(f"  [geocode] network error for '{city}': {exc}")

    # Second attempt: city name only (handles diacritics variants)
    if location is None:
        try:
            time.sleep(1.1)
            location = _geolocator.geocode(city, timeout=10)
        except (GeocoderTimedOut, GeocoderServiceError) as exc:
            print(f"  [geocode] network error (retry) for '{city}': {exc}")

    if location is None:
        cache[city] = None
        _save_cache(cache)
        return None

    cache[city] = {"lat": location.latitude, "lon": location.longitude}
    _save_cache(cache)
    return location.latitude, location.longitude


# ── Public loaders ────────────────────────────────────────────────────────────

def _geocode_list(
    cities: list[str], label: str
) -> tuple[pd.DataFrame, list[str]]:
    cache = _load_cache()
    rows: list[dict] = []
    failed: list[str] = []

    print(f"\nGeocoding {len(cities)} {label} cities…")
    for city in cities:
        coords = geocode_city(city, cache)
        if coords is None:
            print(f"  ⚠  FAILED to geocode {label} city: '{city}'")
            failed.append(city)
        else:
            print(f"  ✓  {city}  →  {coords[0]:.4f}, {coords[1]:.4f}")
            rows.append({"City": city, "lat": coords[0], "lon": coords[1]})

    df = pd.DataFrame(rows, columns=["City", "lat", "lon"])
    return df, failed


def load_green_cities(
    path: str = "school_protests.xlsx",
) -> tuple[pd.DataFrame, list[str]]:
    """
    Load green (protest) cities from school_protests.xlsx.

    Reads every row and includes 'Název školy / univerzity' as 'School'.
    Unique cities are geocoded once; coordinates are merged back to all rows.
    Returns (DataFrame[City, School, lat, lon], failed_city_names).
    """
    df = pd.read_excel(path)
    df.columns = df.columns.str.strip()
    if "Město" not in df.columns:
        raise ValueError(
            f"Column 'Město' not found in {path}.\n"
            f"Available columns: {list(df.columns)}"
        )

    school_col = "Název školy / univerzity"
    df["Město"] = df["Město"].str.strip()
    df = df.dropna(subset=["Město"]).copy()
    df["School"] = df[school_col].fillna("").str.strip() if school_col in df.columns else ""

    # Geocode unique cities only (reuses cache for efficiency)
    unique_cities = df["Město"].unique().tolist()
    cache = _load_cache()
    city_coords: dict[str, tuple] = {}
    failed: list[str] = []

    print(f"\nGeocoding {len(unique_cities)} unique green cities…")
    for city in unique_cities:
        coords = geocode_city(city, cache)
        if coords is None:
            print(f"  ⚠  FAILED to geocode green city: '{city}'")
            failed.append(city)
        else:
            print(f"  ✓  {city}  →  {coords[0]:.4f}, {coords[1]:.4f}")
            city_coords[city] = coords

    # Drop rows whose city could not be geocoded, then merge coords
    df = df[df["Město"].isin(city_coords)].copy()
    df["lat"] = df["Město"].map(lambda c: city_coords[c][0])
    df["lon"] = df["Město"].map(lambda c: city_coords[c][1])

    result = (
        df.rename(columns={"Město": "City"})[["City", "School", "lat", "lon"]]
        .reset_index(drop=True)
    )
    return result, failed


def load_red_cities(
    path: str = "pochod.xlsx",
) -> tuple[pd.DataFrame, list[str]]:
    """
    Load red (march stop) cities from pochod.xlsx, column 'Cities'.
    Returns (DataFrame[City, lat, lon], failed_city_names).
    Order is preserved exactly as in the Excel file.
    """
    df = pd.read_excel(path)
    df.columns = df.columns.str.strip()
    if "Cities" not in df.columns:
        raise ValueError(
            f"Column 'Cities' not found in {path}.\n"
            f"Available columns: {list(df.columns)}"
        )
    cities = df["Cities"].dropna().str.strip().tolist()
    return _geocode_list(cities, "red")
