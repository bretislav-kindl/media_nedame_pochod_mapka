# Nedáme pochod — mapa protestů a trasy pochodu

A Python dashboard that visualises Czech school protest cities and a march route on an interactive and static map, and ranks protest cities by their distance from the march path.

---

## Project structure

```
media_nedame_pochod/
├── school_protests.xlsx   # Input — green cities (columns: Město, Název školy / univerzity)
├── pochod.xlsx            # Input — red cities / march stops (column: Cities)
│
├── geocoding.py           # Geocodes city names → (lat, lon) via Nominatim
├── routing.py             # Fetches road-following route via OSRM public API
├── distance.py            # Computes perpendicular distance from each school row to the route
├── map_viz.py             # Builds Folium interactive map + Matplotlib static PNG
├── dashboard.py           # Streamlit web dashboard — main entry point
│
├── requirements.txt       # Python dependencies
├── geocache.json          # Auto-generated geocoding cache (created on first run)
└── output/
    ├── map_interactive.html   # Saved interactive map
    ├── map_static.png         # Saved static map image
    ├── sorted_cities.xlsx     # Unique cities sorted by distance (City, School, Distance_km, lat, lon)
    └── sorted_schools.xlsx    # All schools sorted by distance (downloadable from Schools tab)
```

---

## Requirements

- Python 3.12+
- Internet connection (for geocoding and OSRM routing on first run)

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Running the dashboard

```bash
streamlit run dashboard.py
```

Then open **http://localhost:8501** in your browser.

### Steps inside the dashboard

1. Click **▶ Načíst a zpracovat data** in the left sidebar.
2. The app will:
   - Geocode all cities from both Excel files (rate-limited to 1 req/sec — takes ~1–2 min on first run).
   - Fetch the road-following route between march stops from OSRM.
   - Compute the perpendicular distance from each protest city to the route.
3. Results appear across four tabs:

| Tab | Contents |
|-----|----------|
| 🗺️ Interaktivní mapa | Zoomable Leaflet map; click any marker for city name and distance |
| 🖼️ Statická mapa | PNG map suitable for printing or export |
| 📋 Tabulka vzdáleností | Unique protest cities ranked by distance; download as Excel |
| 📚 Školy a vzdálenosti | All individual schools ranked by distance with school name; download as Excel |

4. If any city name could not be geocoded, a **yellow warning banner** lists them by name. Correct the spelling in the Excel file and re-run, or report them for debugging.

### Subsequent runs

Geocoding results are cached in `geocache.json`. All cities that were already resolved are returned instantly — only new or previously failed cities hit Nominatim again.

### Output files

After each successful run, the following files are written to the `output/` folder:

- `map_interactive.html` — standalone HTML map (open in any browser, no server needed)
- `map_static.png` — 150 dpi PNG map
- `sorted_cities.xlsx` — columns: `City`, `School`, `Distance_km`, `lat`, `lon` (auto-saved on load)
- `sorted_schools.xlsx` — columns: `Název školy / univerzity`, `Město`, `Vzdálenost od trasy (km)` (downloaded via Schools tab button)

---

## Input file format

### `school_protests.xlsx` — green cities

| Město | Název školy / univerzity |
|-------|-------------------------|
| Praha | Gymnázium Jana Nerudy   |
| Brno  | Masarykova univerzita   |
| Plzeň | ZČU Plzeň               |

Must contain a column named exactly **`Město`**. The column **`Název školy / univerzity`** is optional but required for the Schools tab — if absent, the School column will be blank. Multiple rows with the same city are fully supported (one row per school).

### `pochod.xlsx` — red cities (march stops)

| Cities  |
|---------|
| Ostrava |
| Olomouc |
| Přerov  |

Must contain a column named exactly **`Cities`**. The order of rows determines the order in which stops are visited along the route — no optimisation is applied.

---

## Implementation details

### Geocoding — `geocoding.py`

City names are resolved to GPS coordinates using **Nominatim** (OpenStreetMap geocoder).

- Each query is appended with `, Česká republika` for precision.
- If the first query returns no result, a second attempt is made with the bare city name (handles diacritics edge cases).
- Results are persisted to `geocache.json` to avoid repeated API calls.
- Rate limit: 1 request per second (Nominatim fair-use policy).
- Failed cities are returned in a separate list and surfaced as warnings — they are never silently skipped.
- `load_green_cities` returns **one row per school** (all rows from the Excel file). Unique cities are geocoded once and the coordinates are merged back to every school row. Rows whose city failed geocoding are dropped.

### Road routing — `routing.py`

The route between march stops is fetched from the **OSRM public API** (`router.project-osrm.org`).

- No API key required.
- Cities are visited in the exact order they appear in `pochod.xlsx`.
- The API returns a full GeoJSON geometry (`overview=full`) representing the actual road network path.
- The path is decoded into a list of `(lat, lon)` waypoints used by both the map and the distance module.

### Distance calculation — `distance.py`

Distances are computed geometrically using **Shapely** and **PyProj**.

1. All coordinates (route waypoints and school city points) are projected from **WGS84 (EPSG:4326)** to **UTM Zone 33N (EPSG:32633)** — a metric CRS well-suited to Czech Republic.
2. The projected route waypoints are assembled into a Shapely `LineString`.
3. For each school row, `LineString.distance(Point)` returns the **perpendicular (shortest)** distance to the nearest segment of the route, in metres.
4. Results are converted to kilometres (2 decimal places) and the full DataFrame (including `School` column) is sorted ascending.
5. Schools in the same city will have identical distances since they share the same geocoded coordinates.

### Visualisation — `map_viz.py`

**Interactive map (Folium / Leaflet.js)**
- Green `CircleMarker` for each protest city; popup shows city name and distance from the route.
- Red diamond `CircleMarker` for each march stop.
- Red `PolyLine` along the OSRM road path.
- Saved as a self-contained `.html` file and also embedded live in the Streamlit dashboard.

**Static map (GeoPandas + Matplotlib + Contextily)**
- Czech Republic boundary polygon from the **Natural Earth** dataset (via `geodatasets`).
- All data is projected to **Web Mercator (EPSG:3857)** for correct alignment with the Contextily tile basemap.
- Contextily downloads OpenStreetMap tiles at runtime (requires internet; map renders without tiles if offline).
- Saved as a 150 dpi PNG.

### Dashboard — `dashboard.py`

Built with **Streamlit**. Session state is used so that geocoding and routing results survive tab switches and page interactions without re-running.

- **📋 Tabulka vzdáleností** — displays one row per unique city (deduplicated). If multiple schools share a city, only the city name and its distance appear once.
- **📚 Školy a vzdálenosti** — displays one row per school, showing `Název školy / univerzity`, `Město`, and `Vzdálenost od trasy (km)`, sorted ascending by distance.

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `streamlit` | Web dashboard framework |
| `streamlit-folium` | Embed Folium maps inside Streamlit |
| `folium` | Interactive Leaflet.js map generation |
| `pandas` + `openpyxl` | Reading Excel input files |
| `geopy` | Nominatim geocoding client |
| `requests` | HTTP calls to OSRM API |
| `shapely` | Geometric distance calculations |
| `pyproj` | Coordinate reference system projection |
| `geopandas` | Spatial data handling for static map |
| `geodatasets` | Natural Earth boundary data |
| `matplotlib` | Static map rendering |
| `contextily` | Basemap tile download and rendering |
| `numpy` | Numeric support |

All services used (Nominatim, OSRM) are free and require no API keys.
