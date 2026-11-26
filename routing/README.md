# routing/ — OpenTripPlanner 2 data (Phase 5)

Not in Git: `*.pbf`, `*.zip` (GTFS), `graph.obj`, `graphs/`.

Expected files (copied from the ML person's Drive `01_data/raw`):
- `pune.osm.pbf` (D3, clipped with osmium)
- `pmpml-gtfs.zip`, metro GTFS (D1, D2)
- `build-config.json`, `router-config.json` (committed, added in Phase 5)

Run: `docker compose --profile routing up -d otp`
