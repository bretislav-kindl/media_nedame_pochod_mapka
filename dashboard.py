"""
Main Streamlit dashboard — entry point.

Run with:
    streamlit run dashboard.py
"""
import io
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from geocoding import load_green_cities, load_red_cities
from routing import get_road_path
from distance import compute_distances
from map_viz import build_folium_map, save_folium_map, build_static_map

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Nedáme pochod — mapa",
    page_icon="🗺️",
    layout="wide",
)

st.title("🗺️ Nedáme pochod — mapa protestů a trasy pochodu")

# ── Session state init ────────────────────────────────────────────────────────
_STATE_KEYS = ("green_df", "red_df", "road_path", "distances_df", "failed_green", "failed_red")
for k in _STATE_KEYS:
    if k not in st.session_state:
        st.session_state[k] = None

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Ovládání")
    load_btn = st.button("▶ Načíst a zpracovat data", type="primary", use_container_width=True)
    st.markdown("---")
    st.markdown(
        "🟢 **Zelené body** — školní protesty  \n"
        "🔴 **Červené body** — zastávky pochodu  \n"
        "🔴 **Červená linka** — silniční trasa pochodu"
    )
    st.markdown("---")
    st.caption(
        "Geokódování: Nominatim (OpenStreetMap)  \n"
        "Routing: OSRM veřejné API  \n"
        "Vzdálenosti: UTM Zone 33N (EPSG:32633)"
    )

# ── Data loading ──────────────────────────────────────────────────────────────
if load_btn:
    # Geocoding
    with st.spinner("Geokóduji města… (může trvat minutu kvůli rate-limitu)"):
        green_df, failed_green = load_green_cities(str(BASE_DIR / "school_protests.xlsx"))
        red_df, failed_red = load_red_cities(str(BASE_DIR / "pochod.xlsx"))

    # Surface geocoding failures prominently
    if failed_green or failed_red:
        failed_lines = (
            [f"🟢 **{c}** (school_protests.xlsx)" for c in failed_green]
            + [f"🔴 **{c}** (pochod.xlsx)" for c in failed_red]
        )
        st.warning(
            "### ⚠️ Nepodařilo se geokódovat tato města\n\n"
            "Jsou **vynechána** z analýzy. Zkontrolujte pravopis nebo upřesněte název.\n\n"
            + "\n".join(f"- {line}" for line in failed_lines)
        )
        print("\n" + "=" * 60)
        print("⚠  GEOCODING FAILURES:")
        for line in failed_lines:
            print(f"   {line}")
        print("=" * 60)

    # Routing
    road_path = None
    if len(red_df) >= 2:
        with st.spinner("Načítám silniční trasu (OSRM)…"):
            road_path = get_road_path(red_df)
        if road_path is None:
            st.error("Nepodařilo se načíst silniční trasu z OSRM. Zkontrolujte připojení k internetu.")
    else:
        st.warning("Méně než 2 červená města — trasa nebude zobrazena.")

    # Distances
    distances_df = green_df.copy()
    if road_path and not green_df.empty:
        with st.spinner("Počítám vzdálenosti…"):
            distances_df = compute_distances(green_df, road_path)
    else:
        distances_df["Distance_km"] = None

    # Persist to session state
    st.session_state.green_df = green_df
    st.session_state.red_df = red_df
    st.session_state.road_path = road_path
    st.session_state.distances_df = distances_df
    st.session_state.failed_green = failed_green
    st.session_state.failed_red = failed_red

    # Save Excel output
    if not distances_df.empty and distances_df["Distance_km"].notna().any():
        xlsx_path = OUTPUT_DIR / "sorted_cities.xlsx"
        distances_df[["City", "School", "Distance_km", "lat", "lon"]].to_excel(
            str(xlsx_path), index=False
        )
        print(f"\nSorted cities saved → {xlsx_path}")
        print("\nŠkoly seřazené podle vzdálenosti od trasy pochodu:")
        print(distances_df[["City", "School", "Distance_km"]].to_string(index=False))

    st.success("✅ Data načtena a zpracována!")

# ── Persistent geocoding warning (shown after reload too) ────────────────────
if st.session_state.failed_green or st.session_state.failed_red:
    failed_lines = (
        [f"🟢 **{c}** (school_protests.xlsx)" for c in (st.session_state.failed_green or [])]
        + [f"🔴 **{c}** (pochod.xlsx)" for c in (st.session_state.failed_red or [])]
    )
    st.warning(
        "### ⚠️ Nepodařilo se geokódovat tato města\n\n"
        + "\n".join(f"- {line}" for line in failed_lines)
    )

# ── Main content — tabs ───────────────────────────────────────────────────────
if st.session_state.distances_df is not None:
    tab_interactive, tab_static, tab_table, tab_schools = st.tabs(
        ["🗺️ Interaktivní mapa", "🖼️ Statická mapa", "📋 Tabulka vzdáleností", "📚 Školy a vzdálenosti"]
    )

    with tab_interactive:
        folium_map = build_folium_map(
            st.session_state.green_df,
            st.session_state.red_df,
            st.session_state.road_path or [],
            st.session_state.distances_df,
        )
        save_folium_map(folium_map)
        st_folium(folium_map, use_container_width=True, height=640)

    with tab_static:
        with st.spinner("Generuji statickou mapu…"):
            static_path = build_static_map(
                st.session_state.green_df,
                st.session_state.red_df,
                st.session_state.road_path,
            )
        st.image(str(static_path), use_container_width=True)
        with open(str(static_path), "rb") as f:
            st.download_button(
                label="⬇️ Stáhnout PNG",
                data=f,
                file_name="map_static.png",
                mime="image/png",
            )

    with tab_table:
        # One row per unique city (deduplicated — same city can have multiple schools)
        df_cities = (
            st.session_state.distances_df
            .drop_duplicates("City")
            [["City", "Distance_km"]]
            .copy()
            .reset_index(drop=True)
        )
        df_cities.index = df_cities.index + 1
        df_cities.index.name = "Pořadí"
        df_cities.columns = ["Město", "Vzdálenost od trasy (km)"]

        col_info, col_dl = st.columns([3, 1])
        with col_info:
            st.caption(
                f"Celkem **{len(df_cities)}** měst seřazeno od nejbližšího k nejdál od trasy pochodu."
            )
        with col_dl:
            buf = io.BytesIO()
            df_cities.to_excel(buf, index=True)
            buf.seek(0)
            st.download_button(
                label="⬇️ Stáhnout Excel",
                data=buf,
                file_name="sorted_cities.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        st.dataframe(df_cities, use_container_width=True, height=600)

    with tab_schools:
        df_schools = (
            st.session_state.distances_df
            [["School", "City", "Distance_km"]]
            .copy()
            .reset_index(drop=True)
        )
        df_schools.index = df_schools.index + 1
        df_schools.index.name = "Pořadí"
        df_schools.columns = ["Název školy / univerzity", "Město", "Vzdálenost od trasy (km)"]

        col_info2, col_dl2 = st.columns([3, 1])
        with col_info2:
            st.caption(
                f"Celkem **{len(df_schools)}** škol seřazeno od nejbližší k nejdál od trasy pochodu."
            )
        with col_dl2:
            buf2 = io.BytesIO()
            df_schools.to_excel(buf2, index=True)
            buf2.seek(0)
            st.download_button(
                label="⬇️ Stáhnout Excel",
                data=buf2,
                file_name="sorted_schools.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_schools",
            )

        st.dataframe(df_schools, use_container_width=True, height=600)

else:
    st.info(
        "👈 Klikněte na **▶ Načíst a zpracovat data** v postranním panelu pro zobrazení mapy."
    )
