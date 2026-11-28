# Swapping a model from stub to trained (and back)

This is the step-by-step version of Backend Guide §10.4 for this repo. It covers both sides: the ML person
approves a model and the backend switches its flag. Do one model at a time. The suggested order (Backend Guide
§10.4): fare (already real), crowd, delay, eta, lastmile, safety, rank last.

The stub never goes away. `ModelClient` falls back to it on any error or timeout, and ml-serving falls back to
its rules version on any error, a timeout (150 ms), a wrong item count or an output that breaks the contract.

## 0. Vocabulary

| Thing | Where | Meaning |
|-------|-------|---------|
| `USE_STUB_<MODEL>` | `.env` / compose env of the api | `true`: the backend runs `app/stubs` locally. `false`: it calls `MODEL_BASE_URL/predict/<model>` |
| `registry.json` | `ml/TravelAI/03_models/` (+ copy in `06_serving_bundle/`) | **production**: which version ml-serving serves per model |
| `registry_staging.json` | same folders | **staging**: starts as a copy of `registry.json`; simulated / candidate models go here |
| `ML_REGISTRY_FILE` | `.env` / shell, read by compose | which registry ml-serving reads (`registry.json` by default) |
| `-sim` suffix | version folder, `model_version` | trained on simulated data: staging only, always labelled an estimate |

## 1. ML side: train, compare, approve

```powershell
.\.venv\Scripts\Activate.ps1
python -m ml.training.pipeline                     # clean -> simulate -> features -> train -> compare (all models)
# or one model:  python -m ml.training.train_crowd ; python -m ml.training.compare --model crowd
```

- `compare.py` runs the stub and the trained version on the same 1,000 held-out test cases. It writes
  `05_logs/compare/compare_<model>_<version>_<date>.md` / `.json` and `comparison.json` in the version folder.
  `better` = the primary metric improves and p95 latency for 30 items is under 200 ms.

  | Model | Primary metric |
  |-------|----------------|
  | crowd | macro F1 |
  | delay | mean pinball loss |
  | eta | MAE |
  | lastmile | wait MAE |
  | safety | Spearman |
  | rank | top-1 |

- Approve:

  ```powershell
  python ml/scripts/approve_model.py crowd v0.2.0                    # production
  python ml/scripts/approve_model.py crowd v0.2.0-sim --stage staging
  ```

  The approval gates:
  - **Not better than the stub, no `comparison.json`, or a comparison for another version: refused.**
  - **`is_simulated=true`: refused for production** (CLAUDE.md rule 11). Staging is allowed.
  - Rules versions (the stubs) need no comparison. Approving one is the ML-side rollback.
- Approval updates the registry file (previous = old current) and copies the version folder into
  `06_serving_bundle/`. Model files (`model*.txt`, `encoders.json`) are not in Git. Share
  `06_serving_bundle/` through Drive (`ml/scripts/sync_drive.ps1`) or copy it to `models_cache/`.

## 2. Contract tests: stub and real endpoint against the schemas (§10.4 step 2)

```powershell
pytest -q tests/contract ml/serving/tests tests/unit/test_ml_training.py
```

`tests/contract/test_model_swap.py` does the following:
- trains small models into a temp tree;
- approves the better ones for staging;
- runs the stub **and** the real endpoint (in-process ml-serving) on the fixtures, the 1,000 test cases and
  random inputs, checking both against `contracts/models/*.output.json`;
- checks latency for 30 items (< 200 ms), the timeout fallback, and `USE_STUB_CROWD=false` through
  `ModelClient`.

`.	asks.ps1 test-services` runs the whole suite in the `tests` container (`deploy/Dockerfile.test`: API + ML
runtime) with ml-serving up. These tests skip only where the ML libraries or the Pune data are missing (CI has
no data).

If a contract changes, that goes through a pull request both sides approve, with a version bump that keeps the
old contract working (CLAUDE.md rule 3).

## 3. Read the comparison (§10.4 step 3)

Open `ml/TravelAI/05_logs/compare/compare_crowd_<version>_<date>.md`. It shows the stub against the trained
model on every metric, latency, and the verdict. A report marked **Simulated** only proves the pipeline works.

## 4. Staging: ml-serving container on the staging registry (§10.4 steps 4-5)

```powershell
docker compose --profile ml build ml-serving
$env:ML_REGISTRY_FILE = 'registry_staging.json'
docker compose -f docker-compose.yml -f deploy/compose.model-swap.yml --profile ml up -d --build --wait postgres redis ml-serving api
curl.exe -s http://127.0.0.1:9001/registry       # crowd: serving crowd-v0.2.0-sim, kind lightgbm, load_error null
$env:ML_SERVING_URL = 'http://127.0.0.1:9001'; pytest -q tests/integration/test_ml_serving_live.py
python scripts/run_demo.py                      # status ok, Bus 125 rank 1
```

- `deploy/compose.model-swap.yml` sets `USE_STUB_CROWD: "false"` on the api. Add one line per model when
  that model's turn comes.
- Use `127.0.0.1`, not `localhost`, from Windows: `localhost` tries IPv6 first and adds ~200 ms to each new
  connection.

Watch `model_call_log` for a day (error rate, stub rate, latency, model_version):

```powershell
docker compose exec -T postgres psql -U travel -d travel -c "select model, model_version, used_stub, count(*), round(avg(latency_ms)) avg_ms, max(latency_ms) max_ms, count(error) errors from model_call_log where created_at > now() - interval '1 day' group by 1,2,3 order by 1;"
```

Check the timeout fallback: stop ml-serving (`docker compose --profile ml stop ml-serving`) and plan again.
The crowd rows must show `crowd-v0.1.0-rules`, `used_stub = t`, `TimeoutError` and ~300 ms, and the plan
must still be `status ok`.

A simulated model keeps the `crowd_is_estimate` warning (`ModelResult.is_estimate`). Rule 11: never present
it as accurate.

## 5. Production (§10.4 step 6)

Switch production only for a model that is better on **real** data and approved without `--stage`:
1. Set `USE_STUB_CROWD=false` in the production `.env`, keep `ML_REGISTRY_FILE=registry.json`, then
   `docker compose up -d --force-recreate api`.
2. Delay only: set `CALIBRATED_P_ON_TIME=true` once the delay version's `metrics.json` says
   `"calibrated": true` (ECE <= 0.05 on real data). Simulated data never counts as calibrated.

## 6. Roll back (§10.4 step 7)

- **Backend, immediate:** set `USE_STUB_<MODEL>=true` (or drop `deploy/compose.model-swap.yml`) and
  `docker compose up -d --no-deps --force-recreate api`.
- **ML side:** `python ml/scripts/approve_model.py crowd v0.1.0-rules` (production) or add
  `--stage staging`, then restart ml-serving.
- **Back to the production registry:** `Remove-Item Env:ML_REGISTRY_FILE`, then
  `docker compose --profile ml up -d ml-serving`.

## Verified on 2026-11-28 (Phase 11)

The stack on this PC: ml-serving on `registry_staging.json`, and the api with `USE_STUB_CROWD=false`.

| Check | Result |
|-------|--------|
| ml-serving | serves crowd, delay, eta, lastmile and safety v0.2.0-sim with no load errors |
| Live contract + latency tests | 15 passed |
| Demo plan | status ok in ~316 ms, Bus 125 rank 1, `crowd_is_estimate` kept |
| `model_call_log` | `crowd-v0.2.0-sim`, `used_stub = f`, 14-22 ms, 0 errors |
| ml-serving stopped | crowd fell back to `crowd-v0.1.0-rules` with `TimeoutError` at 300 ms; plan ok in ~950 ms |
| Rollback | flag true + production registry: back to the stub |

The stopped-ml-serving test found one problem: the next-bus node budget (300 ms) equalled the model timeout,
so the node gave up first. The budget is now 450 ms (`app/core/timing.py`).
