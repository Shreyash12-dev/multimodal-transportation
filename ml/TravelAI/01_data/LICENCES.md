# Data sources and licences

Record every dataset before it is used (CLAUDE.md rule 13, Doc 1 §5). One row per source. Each row says whether
the data may be stored and whether it may be used for training. Download scripts are in
`04_notebooks/data_download/`; typed sheets are in `04_notebooks/data_download/manual/`.

| ID | Dataset | Source URL | Licence / terms | Storage allowed | Training allowed | Downloaded on | Notes |
|----|---------|------------|-----------------|-----------------|------------------|---------------|-------|
| D1 | Bus GTFS: Transitland search (PMPML, BEST, Nashik) | https://transit.land (REST v2, `TRANSITLAND_API_KEY`) | Per-feed licence shown by Transitland; Transitland API terms | per feed licence | per feed licence | not yet (no key) | `d1_gtfs.py`. Record each feed's licence here when downloaded |
| D1 | Pune GTFS **built from published data** (fallback) | PMPML routes (https://pmpml.org) and Maha-Metro line maps (https://www.punemetrorail.org), typed into `manual/pune/` | Own compilation of public facts (stop names, corridors, station order); coordinates approximate, timetable headway-based | yes | yes (mark as built, not official) | 2026-11-27 | `build_gtfs_pune.py`; `is_built_from_published_data=true`; route numbers other than 125 are corridor codes |
| D2 | Metro and suburban rail timetables | https://www.punemetrorail.org, https://enquiry.indianrail.gov.in (NTES) | Official pages; no public API. NTES scraping not permitted without checking terms, so timetables are typed by hand | yes (typed copies) | yes | templates 2026-11-27 | `d2_metro_rail.py`; Pune-Lonavala station list in `manual/pune/rail_stations.csv`; timetable not typed yet |
| D3 | OpenStreetMap: Geofabrik India Western Zone | https://download.geofabrik.de/asia/india/western-zone/western-zone-latest.osm.pbf (link checked on https://download.geofabrik.de/asia/india.html) | ODbL 1.0: attribution "(c) OpenStreetMap contributors"; share-alike on derived databases | yes | yes | 2026-11-27 | `d3_osm.py`; 223 MB PBF; Pune features extracted with pyosmium |
| D3 | OpenStreetMap: Overpass API (alternative) | https://overpass-api.de | ODbL 1.0; Overpass usage policy (light use, no bulk) | yes | yes | not used (servers at capacity on 2026-11-27) | `d3_osm.py --engine overpass` |
| D4 | PMPML fares (stages from 1 Jun 2025) | https://www.punekarnews.in/pune-pmpml-fare-hike-comes-into-effect-from-today-daily-and-monthly-passes-get-costlier/, https://pmpml.org | Public tariff (facts) | yes | yes | typed 2026-11-27 | verification `news` / `provisional`: press reports conflict; type the official chart |
| D4 | Pune Metro fare slabs | https://yometro.com/pune-metro-fare, https://www.punemetrorail.org | Public tariff | yes | yes | typed 2026-11-27 | Rs 10-35 slabs, `news` |
| D4 | Pune / PCMC RTA auto tariff (from 1 Sep 2026) | https://www.punekarnews.in/?p=243708 | Public notice (facts) | yes | yes | typed 2026-11-27 | Rs 30 for 1.5 km + Rs 20/km, 25% night; `news` |
| D4 | MMRTA auto / taxi tariff (from 1 Sep 2026) | https://www.freepressjournal.in/mumbai/mumbai-taxi-auto-fares-to-rise-from-september-1-minimum-fares-to-increase-from-31-to-33-and-26-to-27 | Public notice | yes | yes | typed 2026-11-27 | auto Rs 27 + 18.22/km, taxi Rs 33 + 21.90/km; `news` |
| D4 | Mumbai metro, Mumbai suburban, IR second class, Nashik bus and taxi, Pune taxi | operator / RTO sites (see `manual/fares/*.csv` source_url) | Public tariffs | yes | yes | typed 2026-11-27 | `provisional`: not checked against notices; the app labels them as estimates |
| D5 | Place gazetteer: manual sheet | Own work (`manual/gazetteer/pune.csv`) | Own data | yes | yes | 2026-11-27 | en/mr/hi names + aliases; 38 Pune landmarks |
| D5 | Place gazetteer: OSM landmarks | OpenStreetMap (D3 extract) | ODbL 1.0 | yes | yes | 2026-11-27 | `d5_gazetteer.py`; 1,487 OSM rows for Pune |
| D6 | Weather history (Open-Meteo archive, ERA5) | https://archive-api.open-meteo.com | CC BY 4.0, attribution "Open-Meteo.com"; free tier for non-commercial use | yes | yes | 2026-11-27 | `d6_weather.py`; Pune hourly precipitation + temperature_2m, Nov 2025-Oct 2026 |
| D7 | Maharashtra 2026 holidays | GAD notification (https://gad.maharashtra.gov.in); dates cross-checked on https://www.officeholidays.com/countries/india/maharashtra/2026 | Public notification (facts) | yes | yes | typed 2026-11-27 | `d7_holidays.py`; Diwali dates `news`, other lunar dates `provisional` |
| D7 | Festivals, events, exam periods | PMC, Maharashtra Board, SPPU sites (see sheet) | Public facts | yes | yes | typed 2026-11-27 | windows approximate (`provisional`) |
| D1 | Mumbai BEST GTFS **built from published data** (fallback) | Curated corridors typed into `manual/mumbai/` from general knowledge of the roads (no operator page read); numbered routes and all stop positions from OpenStreetMap | Own compilation (corridors); ODbL 1.0 (OSM positions and routes) | yes | yes (mark as built, not official) | 2026-11-29 | `build_gtfs_city.py`; codes M01-M15 are corridor codes, not BEST numbers; headways assumed |
| D1 | Nashik Citilinc GTFS **built from published timetables** (fallback) | BusKosh Citilinc pages (https://buskosh.app/citilinc-bus-timetable, "updated October 2026"), a third-party app quoting published schedules | **Terms not checked.** Only facts were typed (route numbers, stop names and order, frequency, first / last bus). Confirm with BusKosh or replace with Citilinc data before any public or commercial use | yes (typed copy) | ask first | 2026-11-29 | `manual/nashik/routes.csv`; stop positions from OSM, typed, or interpolated |
| D2 | Mumbai Metro and suburban rail **built from OSM route relations** | OpenStreetMap relations listed in `manual/mumbai/osm_lines.csv` | ODbL 1.0 | yes | yes (mark as built) | 2026-11-29 | `d2b_osm_lines.py`; stop order and positions from OSM; headways, speeds and service hours are assumptions, not a timetable |
| D3 | OpenStreetMap: Mumbai and Nashik clips and tag extracts | Geofabrik Western Zone file of 2026-11-27 | ODbL 1.0 | yes | yes | 2026-11-29 | `d3_osm.py`; Mumbai 16,667 features, Nashik 721 |
| D4 | BEST bus fares (9 May 2025) | https://www.lokmattimes.com/mumbai/mumbai-best-bus-fares-revised-from-today-check-ac-and-non-ac-buses-new-ticket-rates-a517 and Free Press Journal reports | Public tariff (facts) | yes | yes | typed 2026-11-29 | read as search summaries (the page refused a fetch); up to 10 km `news`, longer `provisional` |
| D4 | Nashik RTA auto tariff (from 6 Jul 2026) | https://nashikcalling.com/nashik-city-rto-news-20072026-1/ | Public notice (facts) | yes | yes | typed 2026-11-29 | Rs 35 for 1.5 km + Rs 23/km, `news`; night surcharge not stated (25 % assumed) |
| D5 | Gazetteer: Mumbai (43) and Nashik (27) manual sheets + OSM landmarks | Own work (`manual/gazetteer/`); coordinates from OSM where a place of that name exists; D3 extracts | Own data / ODbL 1.0 | yes | yes | 2026-11-29 | `d5_gazetteer.py`; 2,505 Mumbai and 370 Nashik places |
| D6 | Weather history, Mumbai and Nashik | https://archive-api.open-meteo.com | CC BY 4.0, non-commercial free tier | yes | yes | 2026-11-29 | Nov 2025-Oct 2026 |
| D7 | City events: Mount Mary Fair, Mahaparinirvan Din (Mumbai); Simhastha Kumbh Mela days (Nashik) | Kumbh: https://www.deccanherald.com/india/maharashtra/cm-fadnavis-announces-schedule-of-simhastha-kumbh-mela-3567647 and others; Mumbai events from general knowledge | Public facts | yes | yes | typed 2026-11-29 | Kumbh `news`, Mumbai events `provisional` (source pages not read) |
| D11, D12 | Auto stands and safety signals, Mumbai and Nashik | Own seed lists (`manual/auto_stands/`) + D3 extracts | Own data / ODbL 1.0 | yes | yes | 2026-11-29 | 105 Mumbai and 11 Nashik stands |
| - | Test fixtures: OTP responses for the Mumbai and Nashik sample trips (`tests/fixtures/otp_mumbai`, `otp_nashik`) | Our own OTP server on the graph above | ODbL 1.0 (OSM-derived geometry) | yes (committed) | not training data | 2026-11-29 | `scripts/record_otp_fixtures.py --city` |
| D8 | Live bus positions | | | | | | |
| D9 | Road traffic travel times | | Check API terms on caching/storage | | | | |
| D10 | Crowd feedback (own app) | — | Own data, anonymised, no user id | yes | yes | | |
| D11 | Auto stands: seed list + OSM amenity=taxi + field survey | Own work, OSM (ODbL 1.0) | Own data / ODbL | yes | yes | 2026-11-27 | `d11_auto_stands.py`; survey templates in raw/lastmile_survey/ |
| D12 | Safety signals (OSM) | OpenStreetMap (D3 extract) | ODbL 1.0 | yes | yes | 2026-11-27 | `d12_safety.py`; lamps, police, hospitals, 24/7 shops, lit ways, footways |
| D13 | Crime / incident statistics | | | | | | |
| D14 | Accessibility tags (OSM kerb, wheelchair) | OpenStreetMap (D3 extract) | ODbL 1.0 | yes | yes | 2026-11-27 | part of osm_features |
| D15 | Language evaluation set: 345 travel queries (en, hi, mr, Hinglish, Marathi-English) | Own work (`scripts/build_language_eval.py` -> `tests/fixtures/language_eval.json`) | Own data | yes | yes | 2026-11-27 | written from hand-written patterns x the D5 manual gazetteer + hand-written queries; not training data. AI4Bharat / Common Voice downloads still to do |
| D16 | App usage logs (own app) | — | Own data, anonymised | yes | yes | | |

## Runtime APIs (called while planning; not datasets)

| API | Used for | URL | Licence / terms | Caching | Since |
|-----|----------|-----|-----------------|---------|-------|
| Open-Meteo forecast | weather input of the crowd, delay, eta and lastmile models | https://api.open-meteo.com/v1/forecast | CC BY 4.0, attribution "Weather data by Open-Meteo.com"; free API for non-commercial use only (commercial: paid API key) | Redis 1 h per city and hour | Phase 7 |
| TomTom Routing (optional, `TRAFFIC_PROVIDER=tomtom`) | api_eta_min for auto / cab legs | https://api.tomtom.com/routing/1/calculateRoute | TomTom developer terms; check the caching / storage clause of the plan before enabling | Redis 15 min per corridor and slot | Phase 7, off until a key is set |
| HERE Routing v8 (optional, `TRAFFIC_PROVIDER=here`) | same as TomTom | https://router.hereapi.com/v8/routes | HERE developer terms; check the caching clause of the plan before enabling | Redis 15 min per corridor and slot | Phase 7, off until a key is set |

## Used by the app (`frontend/`, Phase 12)

| Item | Used for | URL | Licence / terms | Notes |
|------|----------|-----|-----------------|-------|
| OpenStreetMap standard raster tiles | "Pick on map" (S06) | https://tile.openstreetmap.org/{z}/{x}/{y}.png | Data ODbL 1.0; tile usage policy https://operations.osmfoundation.org/policies/tiles/ (light use only, identify the app, no bulk or offline download) | "© OpenStreetMap contributors" shown on every map. Development use: set `MAP_STYLE_URL` to an own or commercial tile server before launch |
| Mukta (`@expo-google-fonts/mukta`, Ek Type) | app text in en / hi / mr | https://fonts.google.com/specimen/Mukta | SIL Open Font License 1.1 | weights 400, 500, 600 bundled with the app (Phase 12.5; replaced Noto Sans) |
| Material Design Icons (through `@expo/vector-icons`) | app icons | https://pictogrammers.com/library/mdi/ | Apache-2.0 (icons and font) | one icon family |
| Pune Metro line colours (Purple #903373, Aqua #007CB0) | metro badges | https://en.wikipedia.org/wiki/Module:Adjacent_stations/Pune_Metro | Wikipedia (CC BY-SA 4.0); two colour values read on 2026-11-29 | community source, no official Maha-Metro value found |
| App illustrations (`frontend/src/components/ui/Illustration.tsx`) | onboarding and empty states | own work | Own | flat SVG drawn in code |
| Backend API fixtures (`frontend/mocks/fixtures/`) | mock mode and tests | `tests/fixtures/` | Own data | copied by `npm run fixtures` |

## Pre-trained models (language service, Phase 9; downloaded at run time, not in Git)

| Model | Used for | Source | Licence | Notes |
|-------|----------|--------|---------|-------|
| Whisper "small" via faster-whisper (CTranslate2 weights `Systran/faster-whisper-small`) | ASR en / hi / mr | https://github.com/SYSTRAN/faster-whisper | MIT (code and weights) | CPU int8 by default |
| IndicTrans2 distilled 200M (`ai4bharat/indictrans2-en-indic-dist-200M`, `-indic-en-dist-200M`) + IndicTransToolkit | translation for an English-only parser | https://github.com/AI4Bharat/IndicTrans2 | MIT | gated on Hugging Face: accept the terms, set HF_TOKEN |
| Indic Parler-TTS (`ai4bharat/indic-parler-tts`) + parler-tts | spoken explanations hi / mr / en | https://huggingface.co/ai4bharat/indic-parler-tts | Apache-2.0 | gated on Hugging Face; ~3.8 GB; GPU recommended |
| espeak-ng | TTS fallback | https://github.com/espeak-ng/espeak-ng | GPL-3.0 (run as a separate program, not linked) | Debian package in the lang-service image |

## LLM API (optional, `LLM_PROVIDER`)

| API | Used for | Terms | Data sent |
|-----|----------|-------|-----------|
| Anthropic Messages API (`anthropic`) or an OpenAI-compatible endpoint | parsing the request text; wording the explanation from the facts list | the provider's commercial terms / usage policy | the user's request text, language, time and (for answers) the partial parse; the explanation facts. No user id, no phone, no coordinates |

## Derived training data and models (Phase 11)

| Item | Built from | Licence obligations | Notes |
|------|------------|---------------------|-------|
| Simulated training sets (`processed/sim/*_sim_<date>.parquet`, `is_simulated=true`) | D1/D2 Pune GTFS (built from published timetables), D5 gazetteer, D11 auto stands, D12 OSM safety grid, D6 Open-Meteo weather, D7 holidays, the stub rules | inherits the inputs: OSM-derived parts are ODbL 1.0 (attribution "(c) OpenStreetMap contributors", share-alike for a public derived database); weather CC BY 4.0 "Weather data by Open-Meteo.com" | not committed to Git; never presented as real observations |
| Safety proxy labels (`processed/safety_labels_clean_<date>.parquet`, `label_source=osm_proxy`) | D12 OSM grid + documented weights (`00_docs/safety_label_assumptions.md`) | ODbL 1.0 (derived database) | simulated labels (`is_simulated=true`) |
| Trained models (`03_models/<model>/v*-sim/`, `encoders.json`) | the sets above | `encoders.json` of the safety, delay and last-mile models embeds OSM / GTFS-derived lookups: keep the ODbL attribution with any shared bundle | model files and encoders are not committed (CLAUDE.md rule 12) |
| Real labels when collected: D8 live feed, D9 traffic + sample trips, D10 crowd feedback, D11 wait survey, safety survey | operators' GTFS-Realtime terms, TomTom / HERE terms (check the storage clause before training on API ETAs), own app data (anonymised), volunteer surveys (consent) | per source, add a row to the table above when the first file arrives | |
