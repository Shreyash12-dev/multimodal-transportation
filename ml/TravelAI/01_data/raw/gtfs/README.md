# Raw GTFS (D1)

Save each feed untouched as `<operator>_<YYYY-MM-DD>.zip` (e.g. `pmpml_2026-11-09.zip`); unzip into `01_data/interim/gtfs/<operator>/`.

## Validation notes
Record problems here (empty stops/routes/stop_times, missing coordinates, bad times) per feed and date.

No Transitland key was available on 2026-11-27, so d1_gtfs.py used the fallback build_gtfs_pune.py (curated published data; see 04_notebooks/data_download/manual/pune/). Replace with the operator feed when available.

### pmpml - 2026-11-27
- file: `pmpml_built_2026-11-27.zip`
- is_built_from_published_data: true
- stops 60, routes 17, trips 6099, stop_times 51435
- validation: OK
- notes: fallback feed from manual/pune (approx coordinates, headway-based timetable, corridor codes Cxx instead of unverified PMPML numbers)

### punemetro - 2026-11-27
- file: `punemetro_built_2026-11-27.zip`
- is_built_from_published_data: true
- stops 29, routes 2, trips 992, stop_times 14880
- validation: OK
- notes: fallback feed from manual/pune (approx coordinates, headway-based timetable, corridor codes Cxx instead of unverified PMPML numbers)
