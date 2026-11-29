# routing/: OpenTripPlanner 2 (Phase 5, three cities from Phase 15)

One folder per graph, each with two committed configs:

| Folder | Graph | Feeds |
|---|---|---|
| `all/` | **what the app uses**: Pune, Mumbai and Nashik in one graph | all six below |
| `pune/` | Pune alone | `PMPML`, `PUNEMETRO` |
| `mumbai/` | Mumbai alone | `BEST`, `MUMBAIMETRO`, `MUMBAIRAIL` |
| `nashik/` | Nashik alone | `NASHIK` |

- `build-config.json`: the feeds, the OSM extract(s), timezone Asia/Kolkata.
- `router-config.json`: walk speed 1.33 m/s, 5 itineraries, 1 h search window, a 1 s street-routing timeout and a
  3 s API timeout.

Data and graphs are not in Git (`*.zip`, `*.pbf`, `graph.obj`).

## Build and serve

```
.\tasks.ps1 otp                                           # = .\scripts\build_otp_graph.ps1 (routing/all)
.\scripts\build_otp_graph.ps1 -City nashik -NoServe       # one city, build only
```

1. The script copies the newest GTFS zip of every feed from `ml/TravelAI/01_data/raw/gtfs/` (an operator feed
   `<op>_<date>.zip` is preferred over the fallback `<op>_built_<date>.zip`) and the newest clipped OSM extract of
   every city in the config (`raw/osm/<city>_<date>.osm.pbf`, from `d3_osm.py --clip`).
2. It runs `opentripplanner/opentripplanner:2.6.0 --build --save` and prints the container's peak memory.
3. It starts the compose service `otp` (`--load --serve`, profile `routing`) on that folder and waits for its
   healthcheck, which asks the server for its feeds and passes only when **every expected city's feeds are
   loaded** (`OTP_HEALTH_FEEDS`). `GET /health` of the API reports the same per city (`checks.otp.cities`).

GraphQL (GTFS API): `POST http://localhost:8081/otp/gtfs/v1` (host port `OTP_PORT`). Inside compose the API uses
`http://otp:8080`.

Feed ids map to city prefixes through `app/utils/cities.py` (`BEST:M01` becomes `MUM:M01`). A new feed needs an
entry there and in the `build-config.json` files.

## Router selection

The routing client picks the router from the city box of the trip's origin. All cities use `OTP_URL` by default.
To run a city on its own server, start an OTP on its folder and set `OTP_URL_<CITY>` (`OTP_URL_PUNE`,
`OTP_URL_MUMBAI`, `OTP_URL_NASHIK`). The compose file defines one `otp` service on `OTP_PORT`; a second router
needs its own service or host, which is why one combined graph is the default here.

`docker compose up` serves `routing/all`. `OTP_GRAPH=<city>` with `OTP_HEALTH_FEEDS=<its feeds>` serves one city
(the build script sets both for its own run).

## RAM (measured 2026-11-29, Docker Desktop 7.6 GiB)

| Graph | graph.obj | Build time | Build peak (heap) | Serving |
|---|---|---|---|---|
| all | 62 MB | 130 s | 1.74 GiB (3 g), 1.45 GiB (2 g) | peak under a short load: 1.03 GiB (1 g), 1.09 GiB (1536 m), 1.28 GiB (2 g); **1.27 GiB with 1536 m after two hours** of probes and test runs |
| pune | 25 MB | 55-60 s | 1.10 GiB (3 g) | 0.78 GiB seen with `-Xmx2g` (Phase 5 graph) |
| mumbai | 32 MB | 70 s | 1.20 GiB (3 g) | not measured |
| nashik | 5 MB | 15 s | 0.54 GiB (3 g) | not measured |

Defaults: build `-Xmx2g`; serving `-Xmx1536m` (`OTP_HEAP`) in a 2 GiB container (`OTP_MEM_LIMIT`). The figures
are cgroup peaks, which include some file cache. The data is small (Mumbai's extract is 21 MB, its feeds are
headway-based without shapes); a real BEST feed with all routes would need more, so measure again then.

## Latency

First query after start: about 1.5 s; the API warms every city at startup (`OTP_WARMUP=true`). Warm route-planner
calls (all parallel queries plus the auto + rail round) on the combined graph:

| City | Median | Seen max | Budget |
|---|---|---|---|
| Pune | 180-320 ms | 490 ms | 400 ms (`OTP_TIMEOUT_MS`) |
| Nashik | 95-240 ms | 320 ms | 400 ms |
| Mumbai | 200-470 ms | 770 ms | 800 ms (`planner_budget_ms`, utils/cities) |

Mumbai searches local trains and metro separately and has far denser timetables, hence its own budget.
