"""Create the demo user and its fixtures (Backend Guide §11 step 6).

    python scripts/seed_db.py [--dry-run]

- users: u_demo, phone_hash = hash_phone("9999999999") (HMAC with PHONE_HASH_SECRET; the number itself is not
  stored), language en.
- user_preferences: app default weights (app.schemas.common.DEFAULT_WEIGHTS), max_walk_m 800, night_mode auto,
  voice_replies false.
- saved_places: college = COEP Technological University (18.5293, 73.8568), the acceptance demo destination.
Idempotent (upserts). Delete my data on u_demo removes all three (cascade).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import hash_phone
from app.schemas.common import DEFAULT_WEIGHTS, Weights
from scripts._common import base_parser, point_wkt, run, to_json, with_connection

DEMO_USER_ID: Final = "u_demo"
DEMO_PHONE: Final = "9999999999"
DEMO_SAVED_PLACES: Final[tuple[dict[str, Any], ...]] = (
    {
        "label": "college",
        "name": "COEP Technological University",
        "city": "pune",
        "lat": 18.5293,
        "lon": 73.8568,
    },
)

UPSERT_USER = (
    "INSERT INTO users (id, phone_hash, language) VALUES (:id, :phone_hash, 'en') "
    "ON CONFLICT (id) DO UPDATE SET phone_hash = EXCLUDED.phone_hash"
)
UPSERT_PREFS = (
    "INSERT INTO user_preferences (user_id, weights, max_walk_m, night_mode, voice_replies) "
    "VALUES (:user_id, CAST(:weights AS jsonb), 800, 'auto', false) "
    "ON CONFLICT (user_id) DO UPDATE SET weights = EXCLUDED.weights, max_walk_m = 800, night_mode = 'auto', "
    "voice_replies = false"
)
UPSERT_PLACE = (
    "INSERT INTO saved_places (user_id, label, name, city, geom) "
    "VALUES (:user_id, :label, :name, :city, ST_GeomFromEWKT(:geom)) "
    "ON CONFLICT (user_id, label) DO UPDATE SET name = EXCLUDED.name, city = EXCLUDED.city, "
    "geom = EXCLUDED.geom"
)


def plan() -> dict[str, Any]:
    Weights(**DEFAULT_WEIGHTS)  # validates: six keys summing to 1
    return {
        "user": {"id": DEMO_USER_ID, "phone_hash": hash_phone(DEMO_PHONE)},
        "preferences": {"user_id": DEMO_USER_ID, "weights": to_json(DEFAULT_WEIGHTS)},
        "places": [
            {
                "user_id": DEMO_USER_ID,
                "label": p["label"],
                "name": p["name"],
                "city": p["city"],
                "geom": point_wkt(float(p["lat"]), float(p["lon"])),
            }
            for p in DEMO_SAVED_PLACES
        ],
    }


async def write_conn(conn: Any, p: dict[str, Any]) -> None:
    from sqlalchemy import text

    await conn.execute(text(UPSERT_USER), p["user"])
    await conn.execute(text(UPSERT_PREFS), p["preferences"])
    for place in p["places"]:
        await conn.execute(text(UPSERT_PLACE), place)


async def write(p: dict[str, Any]) -> None:
    await with_connection(lambda conn: write_conn(conn, p))


def main(argv: list[str] | None = None) -> int:
    args = base_parser(__doc__).parse_args(argv)
    p = plan()
    print(
        f"seed: user {DEMO_USER_ID} (phone_hash {p['user']['phone_hash'][:12]}...), default preferences, "
        f"saved places {[x['label'] for x in p['places']]}"
    )
    if args.dry_run:
        return 0
    run(write(p))
    print("demo user seeded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
