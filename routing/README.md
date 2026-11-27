# routing/: OpenTripPlanner 2 (Phase 5)

One folder per city. `routing/pune/` holds two committed configs:

- `build-config.json`: feeds `PMPML` and `PUNEMETRO`, the OSM extract, timezone Asia/Kolkata.
- `router-config.json`: walk speed 1.33 m/s, 5 itineraries, 1 h search window, a 1 s street-routing
  timeout and a 3 s API timeout.

Data and the graph are not in Git (`*.zip`, `*.pbf`, `graph.obj`).

## Build and serve

```
.\scripts\build_otp_graph.ps1            # or: .\tasks.ps1 otp
```

1. The script copies the newest GTFS zips from `ml/TravelAI/01_data/raw/gtfs/`. An operator feed
   `<op>_<date>.zip` is preferred over the fallback `<op>_built_<date>.zip`. The zips land as
   `routing/pune/pmpml.gtfs.zip` and `routing/pune/punemetro.gtfs.zip`.
2. It copies the clipped OSM extract `raw/osm/pune_<date>.osm.pbf` (from `d3_osm.py --clip`) to
   `routing/pune/pune.osm.pbf`.
3. It runs `opentripplanner/opentripplanner:2.6.0 --build --save`, which writes `routing/pune/graph.obj`
   (about 25 MB, about 40 s).
4. It starts the compose service `otp` (`--load --serve`, profile `routing`) and waits for its healthcheck.

GraphQL (GTFS API): `POST http://localhost:${OTP_HOST_PORT:-8080}/otp/gtfs/v1`. Server info: `GET /otp/`.
On this PC `OTP_HOST_PORT=8081`, because another local stack uses 8080. Inside compose the API uses
`http://otp:8080`.

Feed ids map to city prefixes in `app/agents/route_planner/otp_client.py` (`FEED_CITY`): for example
`PMPML:S_2231` becomes `PUN:S_2231`. A new feed (e.g. `pune_rail`) needs an entry in `build-config.json` and in
`FEED_CITY`.

## RAM

| Step | Java heap | Container |
|---|---|---|
| Graph build (Pune) | peaks around 2–2.5 GB (`-Xmx3g`) | separate `docker run` |
| Serving (Pune) | about 1.5–2 GB (`-Xmx2g`) | compose `mem_limit: 3g` |
| Mumbai graph (later) | expect 2–3× Pune | — |

Docker Desktop needs at least 4 GB; 6–8 GB is comfortable with Postgres, Redis and the API running.

## Latency

On the Pune graph the first query after start takes about 1.5 s, and warm plan queries take 60–200 ms. The
API warms OTP at startup (`OTP_WARMUP=true`). A full warm route-planner call (5 parallel queries plus the auto +
metro round) takes about 190–260 ms, inside the 400 ms budget (`OTP_TIMEOUT_MS`).
