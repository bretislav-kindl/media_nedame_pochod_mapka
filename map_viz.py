"""
Visualisation module — builds both map types.

Interactive map : Folium (saved as HTML + returned for Streamlit embedding)
Static map      : GeoPandas + Matplotlib + Contextily basemap (saved as PNG)
"""
import warnings
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")  # non-interactive backend — must be set before pyplot import
import matplotlib.pyplot as plt
import pandas as pd

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ── Country boundary helper ───────────────────────────────────────────────────

def _load_czech_boundary() -> gpd.GeoDataFrame:
    """Load Czech Republic polygon, compatible with both old and new geopandas."""
    world = None
    try:
        import geodatasets
        world = gpd.read_file(geodatasets.get_path("naturalearth lowres"))
    except Exception:
        pass

    if world is None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                world = gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))
        except Exception:
            pass

    if world is None:
        return gpd.GeoDataFrame()

    # Try multiple name variants for Czech Republic
    cz = world[world["name"].isin(["Czech Rep.", "Czechia", "Czech Republic"])]
    if cz.empty and "iso_a3" in world.columns:
        cz = world[world["iso_a3"] == "CZE"]
    return cz


# ── Interactive map (Folium) ──────────────────────────────────────────────────

def build_folium_map(
    green_df: pd.DataFrame,
    red_df: pd.DataFrame,
    road_path: list[tuple[float, float]],
    distances_df: pd.DataFrame | None = None,
) -> folium.Map:
    """
    Build and return a Folium map centred on Czech Republic.

    - Green CircleMarkers for school protest cities (with distance popup)
    - Red CircleMarkers for march stops
    - Red PolyLine for the road-following route
    """
    m = folium.Map(location=[49.75, 15.5], zoom_start=7, tiles="OpenStreetMap")

    # Road path
    if road_path:
        folium.PolyLine(
            locations=road_path,
            color="#CC0000",
            weight=3,
            opacity=0.8,
            tooltip="Trasa pochodu",
        ).add_to(m)

    # Distance lookup map
    dist_lookup: dict[str, float] = {}
    if distances_df is not None and "Distance_km" in distances_df.columns:
        dist_lookup = dict(zip(distances_df["City"], distances_df["Distance_km"]))

    # Green cities
    for row in green_df.itertuples():
        dist = dist_lookup.get(row.City)
        dist_text = f"<br>Vzdálenost od trasy: <b>{dist} km</b>" if dist is not None else ""
        folium.CircleMarker(
            location=[row.lat, row.lon],
            radius=6,
            color="#1a7a1a",
            fill=True,
            fill_color="#2ecc71",
            fill_opacity=0.85,
            tooltip=row.City,
            popup=folium.Popup(f"<b>{row.City}</b>{dist_text}", max_width=220),
        ).add_to(m)

    # Red cities
    for row in red_df.itertuples():
        folium.CircleMarker(
            location=[row.lat, row.lon],
            radius=8,
            color="#8b0000",
            fill=True,
            fill_color="#e74c3c",
            fill_opacity=0.9,
            tooltip=row.City,
            popup=folium.Popup(f"<b>{row.City}</b><br>(zastávka pochodu)", max_width=220),
        ).add_to(m)

    return m


def save_folium_map(m: folium.Map) -> Path:
    out = OUTPUT_DIR / "map_interactive.html"
    m.save(str(out))
    print(f"Interactive map saved: {out}")
    return out


# ── Static map (Matplotlib + GeoPandas) ──────────────────────────────────────

def build_static_map(
    green_df: pd.DataFrame,
    red_df: pd.DataFrame,
    road_path: list[tuple[float, float]] | None = None,
) -> Path:
    """
    Build a static PNG map using GeoPandas + optional Contextily basemap.
    Returns the path to the saved PNG.
    """
    from pyproj import Transformer as _Tr

    # Czech Republic WGS84 bounding box → EPSG:3857 (Web Mercator)
    # Lon: 12.09 – 18.87  /  Lat: 48.55 – 51.06
    _to_3857 = _Tr.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    xmin, ymin = _to_3857.transform(12.09, 48.55)
    xmax, ymax = _to_3857.transform(18.87, 51.06)
    pad_x = (xmax - xmin) * 0.04
    pad_y = (ymax - ymin) * 0.04

    fig, ax = plt.subplots(figsize=(14, 10))
    # Set extent BEFORE contextily so it fetches the correct tiles
    ax.set_xlim(xmin - pad_x, xmax + pad_x)
    ax.set_ylim(ymin - pad_y, ymax + pad_y)

    # Contextily basemap — pass crs explicitly so it always works
    try:
        import contextily as ctx
        ctx.add_basemap(
            ax,
            crs="EPSG:3857",
            source=ctx.providers.OpenStreetMap.Mapnik,
        )
    except Exception as exc:
        print(f"  Basemap unavailable: {exc}")
        ax.set_facecolor("#cde6f0")
        fig.patch.set_facecolor("#cde6f0")

    # Czech Republic boundary (drawn on top of basemap)
    cz = _load_czech_boundary()
    if not cz.empty:
        cz.to_crs(epsg=3857).plot(
            ax=ax, color="none", edgecolor="#333333", linewidth=1.8, zorder=2
        )

    # Road path
    if road_path and len(road_path) > 1:
        from shapely.geometry import LineString as _LS
        line_gdf = gpd.GeoDataFrame(
            geometry=[_LS([(lon, lat) for lat, lon in road_path])],
            crs="EPSG:4326",
        ).to_crs(epsg=3857)
        line_gdf.plot(ax=ax, color="#CC0000", linewidth=2.5, zorder=3, label="Trasa pochodu")

    # Green cities
    if not green_df.empty:
        g_gdf = gpd.GeoDataFrame(
            green_df,
            geometry=gpd.points_from_xy(green_df.lon, green_df.lat),
            crs="EPSG:4326",
        ).to_crs(epsg=3857)
        g_gdf.plot(
            ax=ax, color="#2ecc71", markersize=45, zorder=5, label="Školní protesty"
        )

    # Red cities
    if not red_df.empty:
        r_gdf = gpd.GeoDataFrame(
            red_df,
            geometry=gpd.points_from_xy(red_df.lon, red_df.lat),
            crs="EPSG:4326",
        ).to_crs(epsg=3857)
        r_gdf.plot(
            ax=ax, color="#e74c3c", markersize=80, marker="D", zorder=6, label="Zastávky pochodu"
        )

    ax.set_axis_off()
    ax.legend(loc="lower left", fontsize=11, framealpha=0.9)
    ax.set_title("Česká republika — trasa pochodu & školní protesty", fontsize=14, pad=12)

    out = OUTPUT_DIR / "map_static.png"
    plt.tight_layout()
    plt.savefig(str(out), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Static map saved: {out}")
    return out
