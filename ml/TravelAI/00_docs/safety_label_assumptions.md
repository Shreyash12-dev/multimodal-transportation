# Safety model: label assumptions

Doc 1 Model 4: "There is no standard label, so document your assumptions." This file is the record of them.
Owner: ML person. Code: `04_notebooks/cleaning/build_safety_labels.py`, `ml/training/features/safety_factors.py`.

## Label sources (best first)

| Source | File | Mapping | is_simulated |
|--------|------|---------|--------------|
| Safety survey | `01_data/raw/safety/safety_survey_*.csv` (lat, lon, time, rating 1-5, 5 = felt very safe) | (rating - 1) / 4 | false |
| In-app safety reports (later) | same columns | same mapping | false |
| OSM proxy (used now) | `01_data/processed/safety_grid_pune.csv` (D12) | expert-weighted index below | **true** |

## OSM proxy: assumptions

Per ~500 m grid cell, counts are summed over the 3 x 3 neighbourhood (about 1.5 km x 1.5 km).

- **A1 lighting.** Street lamps and lit ways make a place safer, with diminishing returns:
  `lighting = 1 - exp(-(lamps + 2 x lit_ways) / 6)`.
- **A2 activity.** People around make a place safer.
  - By day: `1 - exp(-(shops + 2 x hospitals + clinics) / 8)`.
  - After sunset only places open at night count: `1 - exp(-(3 x 24h shops + 2 x hospitals) / 4)`.
- **A3 police.** Safety falls with distance to the nearest police station: `exp(-km / 2)`.
- **A4 footpaths.** Mapped footways make walking safer: `1 - exp(-footways / 4)`.
- **A5 weights.**
  - Day: 0.15 lighting, 0.40 activity, 0.30 police, 0.15 footpath.
  - Night: 0.40, 0.25, 0.25, 0.10, and the score is multiplied by 0.9.
  - "Night" means after the city's sunset (`app/utils/sunset.py`).
- **A6 OSM coverage bias (known flaw).** Unmapped areas look unsafe, and well-mapped central areas look safe.
- **A7 no crime data.** There is no open, licensed per-area crime source for Pune. Incident proxies (news,
  police press notes) are not used.
- **user_reports** stays at a neutral 0.6 until real reports exist.

The simulator samples stops and short routes (2-6 points) over these cells. It aggregates a route like the
stub does (0.7 x mean + 0.3 x worst point) and adds survey-like noise (sd 0.06).

## Consequences

- A safety model trained on these labels learns our assumptions back. Its metrics against the proxy (Spearman
  ~0.97) say nothing about real safety. It is never approved for production (`approve_model.py` refuses
  `is_simulated=true`) and the app always labels safety as an estimate.
- To replace the proxy:
  - Collect at least 200 survey ratings per city across day and night (MIN_REAL in `ml/training/datasets.py`).
  - Measure correlation and rank agreement against them, and against a local expert ranking of 20-30 areas
    (`raw/safety/expert_ranking_*.csv`: area or cell, rank).
