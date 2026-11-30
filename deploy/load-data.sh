#!/usr/bin/env bash
# Load the reference data into the production database (Backend Guide §11 order), from ${DATA_DIR}/ml-data:
# its interim/gtfs and processed folders are copies of those under ml/TravelAI/01_data (docs/DEPLOY.md).
# Safe to run again after new data.
#
#   cd deploy && ./load-data.sh                    # Pune, Mumbai and Nashik
#   cd deploy && ./load-data.sh nashik             # one city
#   cd deploy && ./load-data.sh --demo-user        # also create the demo account (9999999999)
set -euo pipefail
cd "$(dirname "$0")"

ENV_FILE="${ENV_FILE:-.env.prod}"
[ -f "$ENV_FILE" ] || { echo "missing deploy/$ENV_FILE (copy env.prod.example)" >&2; exit 1; }
compose=(docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml)
run() { echo "== $*"; "${compose[@]}" run --rm loader python "$@"; }

cities=(pune mumbai nashik)
demo_user=0
for arg in "$@"; do
    case "$arg" in
        pune | mumbai | nashik) cities=("$arg") ;;
        --demo-user) demo_user=1 ;;
        *) echo "unknown argument: $arg" >&2; exit 2 ;;
    esac
done

"${compose[@]}" run --rm migrate
for city in "${cities[@]}"; do
    run scripts/load_gtfs.py --city "$city"
    run scripts/build_headways.py --city "$city"
    run scripts/load_fares.py --city "$city"
    run scripts/load_gazetteer.py --city "$city"
    run scripts/load_auto_stands.py --city "$city"
    run scripts/load_osm_features.py --city "$city"
done
run scripts/load_holidays.py
if [ "$demo_user" = 1 ]; then run scripts/seed_db.py; fi
echo "== done: ${cities[*]}"
