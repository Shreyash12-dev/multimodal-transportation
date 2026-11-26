# TravelAI (local mirror of the Google Drive tree, Doc 1 §7)

```
00_docs/            contracts, data dictionary, licence notes
01_data/raw/        untouched downloads (never edited, never in Git)
01_data/interim/    unzipped and parsed files (not in Git)
01_data/processed/  cleaned tables (not in Git)
01_data/LICENCES.md every data source and its terms
02_features/        feature tables per model (parquet, not in Git)
03_models/          <model>/vX.Y.Z/ + registry.json (binaries not in Git)
04_notebooks/       data_download/, cleaning/, training/
05_logs/            poller and training logs
06_serving_bundle/  latest approved models + schemas for the backend
```

File naming: `<name>_<YYYY-MM-DD>.<ext>`. Simulated data is always marked `is_simulated=true`.
Sync with Drive via rclone: `rclone copy gdrive:TravelAI/06_serving_bundle ../../models_cache`.
