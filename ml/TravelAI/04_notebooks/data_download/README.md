# Data download scripts (Doc 1 §6)

One repeatable script per dataset. Each script saves raw files untouched as
`01_data/raw/<dataset>/<name>_<YYYY-MM-DD>.<ext>` and never overwrites them. Derived tables go to `interim/` or
`processed/`. The scripts use only the standard library and httpx, and run from the repo venv, Colab or a
collector machine. API keys come from the environment or the repo `.env`.

| Script | Dataset | Output | Needs |
|---|---|---|---|
| `d1_gtfs.py` | D1 bus GTFS: searches Transitland for PMPML, BEST and Nashik | `raw/gtfs/<op>_<date>.zip`, `interim/gtfs/<op>/`, `raw/gtfs/README.md` | `TRANSITLAND_API_KEY` (if missing it falls back to the next scripts) |
| `build_gtfs_pune.py` | Fallback Pune GTFS built from `manual/pune/` | `interim/gtfs/pmpml/`, `interim/gtfs/punemetro/` | none |
| `d2b_osm_lines.py` | Stop order and positions of metro, rail and mapped bus routes from OSM route relations (`manual/<city>/osm_lines.csv`) | `manual/<city>/osm_stops.csv`, `osm_routes.csv` (committed) | city extract, `pyosmium` |
| `build_gtfs_city.py` | Fallback Mumbai (`best`, `mumbai_metro`, `mumbai_rail`) and Nashik (`nashik`) GTFS from `manual/<city>/` | `interim/gtfs/<feed>/`, `raw/gtfs/<feed>_built_<date>.zip` | none |
| `d2_metro_rail.py` | D2 metro and rail timetables: templates, typed CSV to GTFS | `raw/railways/`, `interim/gtfs/<city>_rail/` | a typed `manual/<city>/rail_timetable.csv` |
| `d3_osm.py` | D3 OSM: Geofabrik Western Zone PBF, city clip, tag extract | `raw/osm/`, `processed/osm_features_<city>.geojson` | osmium CLI, or `pip install osmium`, or Overpass |
| `d4_fares.py` | D4 fares typed from notices | `raw/fares/`, `processed/fare_rules.csv` (committed) | none |
| `d5_gazetteer.py` | D5 manual sheet plus OSM landmarks | `processed/gazetteer_<city>.csv` | D3 output (optional) |
| `d6_weather.py` | D6 Open-Meteo hourly history, monthly or `--daily` | `raw/weather/<city>_<YYYY-MM>_<date>.csv` | none |
| `d7_holidays.py` | D7 holidays, festivals, exams | `processed/holidays_events.csv` | none |
| `d11_auto_stands.py` | D11 auto stands and survey templates | `processed/auto_stands_<city>.csv`, `raw/lastmile_survey/` | D3 output (optional) |
| `d12_safety.py` | D12 safety and accessibility features | `processed/safety_features_<city>.geojson`, `safety_grid_<city>.csv` | D3 output |

To run the whole pipeline and load all three cities (everything in Docker): `.\scripts\load_all.ps1 -Download`
(`-City nashik` for one). To extract OSM by hand, use the official Python container:

```
docker run --rm -v "${PWD}:/srv" -w /srv python:3.11-slim sh -c "apt-get update -qq && apt-get install -y -qq libexpat1 && pip install -q osmium==4.0.2 && python -I ml/TravelAI/04_notebooks/data_download/d3_osm.py --city pune --extract --engine pyosmium"
```

Every source and its licence is recorded in `01_data/LICENCES.md`.
