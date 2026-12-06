# Performance (Phase 16, measured 29-30 November 2026)

Budgets: Backend Guide §12 (server) and Frontend Guide §12 (app). All numbers below were measured on one
development laptop, not on a server or a phone.

## Summary

| Target | Result |
|---|---|
| Server total under 2 s | **Met** in normal runs: acceptance demo p95 303-326 ms, 21 varied trips p95 484 ms. Missed once under heavy load (2.2 s) |
| Conversation 600 ms | Met for our code (p95 35 ms). **A real LLM was never measured** (no key) |
| Route planner 400 ms | Met at normal speed (p95 382 ms). Exceeded **on purpose** when OTP is slow (p95 1,159 ms) |
| Last-mile + scoring 500 ms | Met when warm (p95 90 ms; first pass after start 266 ms) |
| Next-bus + what-if 200 ms | Met when warm (p95 16 ms). **Missed on the first requests** after a start (p95 207-306 ms) |
| Decision + explanation 300 ms | Met (p95 2 ms; templates, no LLM wording) |
| App: first result within 2.5 s | Met unthrottled and usually on the "low-end" profile; **borderline on "very low-end"** |
| App: 30 cards at 60 fps | Met unthrottled. **Not met** on either throttled profile (web emulation, not a phone) |

## Acceptance demo: every node against its budget

Hinjewadi Phase 1 → COEP, Rs 100, by 9 AM, `now` 2026-11-12T07:40 (the CLAUDE.md demo as a form request), on the
live route engine and database. Two runs of 30 searches each (a new route search every time), 30 November 2026.

| Step / node (ms) | Budget | Run 1: p50 / p95 | Run 2: p50 / p95 |
|---|---|---|---|
| start | - | 0 / 1 | 0 / 1 |
| route planner | 400 | 193 / 268 | 176 / 281 |
| last mile (parallel) | - | 9 / 14 | 8 / 24 |
| transit scoring (parallel) | - | 7 / 11 | 7 / 11 |
| finish scoring | - | 5 / 7 | 4 / 8 |
| **last-mile + scoring** | 500 | 14 / 21 | 13 / 28 |
| next-bus + what-if | 200 | 9 / 14 | 8 / 15 |
| decision | - | 0 / 1 | 0 / 0 |
| enrich | - | 0 / 0 | 0 / 0 |
| explain (template) | - | 0 / 0 | 0 / 0 |
| **decision + explanation** | 300 | 0 / 1 | 0 / 0 |
| conversation | 600 | not run for a form request | |
| **total** | **2000** | **225 / 303** (max 331) | **216 / 326** (max 426) |

- **First request after a start**: 1,021 and 1,095 ms in total. Last-mile + scoring took 682-693 ms there, over
  its 500 ms line (first database connections and weather).
- **Asked again at once** (re-plan): about 30 ms.
- **Under heavy load the 2 s limit was missed.** A third run taken while a Docker image was being built, with the
  PC short of memory, gave total p50 434, p95 1,544 and one request at 2,206 ms; 29 of 30 answered `ok`, several
  with fallbacks. A server needs spare CPU and memory.
- With the fixed test data (`tests/e2e/test_demo_request.py`) the demo takes tens of milliseconds and the test
  requires under 2 s.

## Server: how it was measured

- `scripts/benchmark_latency.py`: the Pune demo plus 20 varied requests (8 Pune, 7 Mumbai, 5 Nashik; one of
  the Pune ones typed text), against the real route engine (one OTP 2.6 graph), PostGIS, Redis and ml-serving.
  Nearest-rank percentiles.
- **Before** is commit `0d192de` (Phase 15) run with the same script on the same machine the same evening.
- Three kinds of pass:
  - **first pass**: a process that has just started (OTP warmed, caches empty), 21 requests;
  - **new trips**: a running process asked for trips it has not searched (route cache and the routing client's
    memory emptied before each pass), 10 passes, 210 requests;
  - **re-plan**: the same trips again at once (new priorities, language or budget), 21 requests.
- Machine: 12 logical CPUs, Docker Desktop with 7.6 GB, a second unrelated stack running. Host load varied a
  lot between runs (see "Noise").
- Text requests use a scripted LLM that answers at once, so the conversation figure holds our code only.

## Server: results (p50 / p95 in ms)

### Stub models (the default configuration)

| Step | Budget | New trips, before | New trips, after | Re-plan, before | Re-plan, after |
|---|---|---|---|---|---|
| conversation | 600 | 107 / 132 | **19 / 35** | 102 / 102 | 22 / 22 |
| route planner | 400 | 225 / 427 | 203 / 382 | 220 / 430 | **3 / 11** |
| last-mile + scoring | 500 | 34 / 101 | 31 / 90 | 33 / 88 | 29 / 81 |
| next-bus + what-if | 200 | 7 / 17 | 6 / 16 | 7 / 13 | 7 / 12 |
| decision + explanation | 300 | 0 / 2 | 0 / 2 | 0 / 1 | 0 / 1 |
| **total** | 2000 | 297 / 551 | 258 / 484 | 293 / 495 | **56 / 143** |

- Answers with a partial route search: 7 of 210 before, 3 of 210 after.
- First pass after a start, total: 302 / 1,008 before, 330 / 663 after.
- The demo request alone, new search: p50 259 ms (max 387) after, 286 ms (438) before.
- Slowest trips (p50 total): Andheri → BKC 500 ms, Bandra → Powai 421 ms, Borivali → Churchgate 402 ms. Mumbai
  has its own 800 ms planner budget (`app/utils/cities.py`).

Orchestrator nodes, new trips, after: start 0/1, route_planner 203/382, last_mile 21/74, transit_scoring
11/22 (parallel with last_mile), finish_scoring 9/19, next_bus_whatif 6/16, decision 0/2, enrich 0/0, explain
0/0. "last-mile + scoring" is the slower of the two parallel nodes plus finish_scoring.

### All seven models served over HTTP by ml-serving (`--models remote`)

| Step | New trips, before | New trips, after | Re-plan, before | Re-plan, after |
|---|---|---|---|---|
| conversation | 100 / 111 | 18 / 26 | 113 / 113 | 15 / 15 |
| route planner | 204 / 366 | 194 / 380 | 227 / 388 | 3 / 5 |
| last-mile + scoring | 52 / 121 | 55 / 131 | 59 / 131 | 61 / 128 |
| next-bus + what-if | 20 / 38 | 21 / 39 | 20 / 29 | 20 / 36 |
| decision + explanation | 5 / 9 | 5 / 9 | 5 / 9 | 5 / 8 |
| **total** | 308 / 511 | 291 / 564 | 328 / 534 | **101 / 183** |

New trips did **not** get faster here (p95 511 → 564 ms, within the noise between runs). ml-serving ran the
rules versions; trained models would add their own time (under 11 ms per batch in process, Phase 11).

### A slow route engine (OTP limited to 1.5 CPUs)

This imitates a small or loaded server. 5 passes, 105 new-trip requests.

| | Before | After |
|---|---|---|
| Answered `ok` | **0 of 105** (every one "route planning unavailable") | **104 of 105** |
| Route planner p50 / p95 | 405 / 440 (gave up) | 550 / 1,159 |
| Total p50 / p95 | 418 / 461 (error answers) | 602 / 1,218 |
| Answers with a partial route search | 105 of 105 | 78 of 105 |

The old planner stopped every search at 400 ms and had nothing left to answer with. It now treats 400 ms as the
target and lets the two searches that carry the answer run up to 1.2 s.

### Over HTTP (login, database, saving included)

100 uncached plans per endpoint against the running API container, all `ok`.

| | p50 | p95 | max |
|---|---|---|---|
| `POST /v1/plan` (client time) | 264 | 488 | 694 |
| `POST /v1/plan` (server `latency_ms`) | 236 | 456 | 663 |
| `/v1/plan/stream`: ranked list arrives | 243 | 409 | 691 |
| `/v1/plan/stream`: done | 250 | 412 | 696 |

The stream's two events are only milliseconds apart because no LLM is configured. With one, the explanation may
take up to 900 ms after the list; **that gain is not measured**. The app does not use the stream yet (React
Native's `fetch` does not stream; `expo/fetch` would be needed).

### Noise

The first baseline, taken while the PC was busy with other programs, showed 85 of 208 requests ending in
`error` (route engine timeouts), against 0 of 210 an hour later with the same code. Differences of 10-20 % between
runs are not meaningful on this machine.

## Server: what changed

| Change | Where | Effect |
|---|---|---|
| Place search can use its trigram indexes (`ILIKE`, not `lower(..) LIKE`) | `app/data/gazetteer.py` | one query 94 → 22 ms in Postgres; conversation p50 107 → 19 ms |
| Route search of a trip kept 2 minutes in Redis (`routes:{hash}`) | orchestrator | re-plans: total p95 495 → 143 ms |
| CAR paths and nearest stations kept 1 hour in memory | `routing_client` | they do not depend on the time; the car search was often the slowest |
| No walking search when the straight line is beyond OTP's 2 h walking cap | route planner | one useless query less on long trips |
| Soft (400 ms) and hard (1,200 ms) planner limits | route planner | the slow-engine table above |
| OTP warm-up runs every mode set, retried until OTP answers | `app/main.py` | an API that starts before OTP still gets warmed |
| One keep-alive client per outside service | `app/clients/http_pool.py` | no new TCP / TLS connection per weather, traffic, geocoder or voice call (not timed on its own) |
| Display fields added before the explanation is worded | graph | the ranked list is complete earlier (stream) |
| One probe of the language service at a time | `service_health.py` | see below |

Already in place and unchanged: one batch per model, the parallel last-mile / transit-scoring fork, and Redis
caching of crowd and safety per segment and hour (only for answers of a real model: a stub is faster than Redis).

**Resolver starvation (found in the production smoke test).** Looking up the name of a service that is not
running takes 3-4 s inside a Docker network. Each lookup holds one of the event loop's 16 resolver threads
(fewer on a small VM); with 20 in flight, a Redis lookup waited 3.1 s, its 200 ms connect timeout fired, and
the cache and rate limits switched off for a few seconds. There is now one probe at a time, and an empty
`ASR_URL` means voice is not deployed.

## App: how it was measured

Production web export, headless Microsoft Edge, 360 x 740 viewport, CDP CPU and network throttling, against the
live API. **This is an emulation, not an Android phone**: native views and native scrolling behave differently.

| Profile | CPU | Network |
|---|---|---|
| desktop | 1x | none |
| low-end Android | 4x slower | 150 ms, 1.6 Mbit/s down |
| very low-end | 6x slower | 400 ms, 400 kbit/s down |

### Press "Find routes" → first journey card (5 new searches each, ms)

| Profile | Software rendering: median (max) | GPU rendering: median (max) |
|---|---|---|
| desktop | 477 (756) | 461 (789) |
| low-end Android | 1,679 (1,885) | 1,540 (1,972) |
| very low-end | **2,774** (2,938) | 2,344 (**3,100**) |

An earlier run of the same build gave 1,850 (3,067) and 2,009 (2,183) for the two throttled profiles. Verdict:
inside 2.5 s on the low-end profile apart from one 3.1 s outlier (the first search of a session also loads the
Results code, a web-only cost); not reliably inside it on the very low-end one.

### Flinging a list of 30 cards (2,400 px/s, moved by script)

| Profile | Frames per second | 95th percentile frame |
|---|---|---|
| desktop | 60 | 17 ms |
| low-end Android | 18-47 across runs | 50-200 ms |
| very low-end | 13-21 | 167-233 ms |

- Only 9 of the 30 cards exist in the page at a time: the list is virtualised as intended.
- The same build varied between 17 and 47 fps from run to run. Two changes were tried (a memoised
  `renderItem`, switching off FlashList's position keeping); neither made a measurable difference, so neither was
  kept. **No app code was changed for scrolling speed.**
- A CPU profile of the scroll showed no single app component standing out. The next step is a real device:
  Android Studio's profiler or Expo's performance monitor on a preview build, with 30 results.
- `frontend/__tests__/ResultsPerformance.test.tsx` guards that only part of the list is drawn and that opening a
  sheet does not redraw the cards.

## Not measured

- Any concurrent load (every benchmark sends one request at a time).
- A real LLM, trained models, a traffic provider, speech recognition and speech output.
- A cloud VM, a phone network, a physical phone.

## Running it again

```powershell
# per-node figures, inside Docker (a spare Redis database: the benchmark empties it)
docker compose --profile test run --rm --no-deps -v "${PWD}:/srv" -e REDIS_URL=redis://redis:6379/5 -e LOG_LEVEL=ERROR `
    tests python scripts/benchmark_latency.py --repeat 10 --models stub --out report.json
# the acceptance demo alone, 30 searches, per node
docker compose --profile test run --rm --no-deps -v "${PWD}:/srv" -e REDIS_URL=redis://redis:6379/5 -e LOG_LEVEL=ERROR `
    tests python scripts/benchmark_latency.py --only demo --date 2026-11-12 --repeat 30
# over HTTP against the api container (creates throwaway accounts and deletes them)
docker compose --profile test run --rm --no-deps -v "${PWD}:/srv" tests `
    python scripts/benchmark_latency.py --http http://api:8000 --repeat 5
```

Live latency of a running server: `GET /metrics` (`travel_plan_node_duration_seconds`,
`travel_http_request_duration_seconds`) and `GET /v1/models/status`.
