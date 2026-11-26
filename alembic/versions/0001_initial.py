"""Initial schema: extensions, all tables of Backend Guide §5 (+ osm_features, device_tokens), indexes.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-27

GIST indexes on every geom column, GIN trigram indexes on stop and gazetteer names and on gazetteer aliases
(through an IMMUTABLE array_to_string wrapper), btree on request_id columns and route_id+stop_id+hour (headways
primary key). Generated from app/data/db.py, then edited; later schema changes get their own revisions.
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALIASES_FN = "travel_immutable_array_to_string"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        f"CREATE OR REPLACE FUNCTION {ALIASES_FN}(text[]) RETURNS text "
        "LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT array_to_string($1, ' ') $$"
    )
    op.create_table(
        "auto_stands",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_auto_stands_city")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auto_stands")),
    )
    op.create_index("ix_auto_stands_geom", "auto_stands", ["geom"], unique=False, postgresql_using="gist")
    op.create_table(
        "crowd_feedback",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("route_id", sa.String(length=64), nullable=False),
        sa.Column("stop_id", sa.String(length=64), nullable=False),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("crowd", sa.String(length=8), nullable=False),
        sa.Column("could_board", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_crowd_feedback_city")),
        sa.CheckConstraint(
            "crowd IN ('Empty', 'Seats', 'Standing', 'Packed')", name=op.f("ck_crowd_feedback_crowd")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crowd_feedback")),
    )
    op.create_index("ix_crowd_feedback_created_at", "crowd_feedback", ["created_at"], unique=False)
    op.create_index(
        "ix_crowd_feedback_route_id_stop_id_time",
        "crowd_feedback",
        ["route_id", "stop_id", "time"],
        unique=False,
    )
    op.create_table(
        "fare_rules",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("mode", sa.String(length=8), nullable=False),
        sa.Column("base_fare", sa.Float(), nullable=False),
        sa.Column("per_km", sa.Float(), nullable=True),
        sa.Column("night_pct", sa.Float(), server_default="0", nullable=False),
        sa.Column("min_fare", sa.Float(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=8), server_default="meter", nullable=False),
        sa.Column("max_km", sa.Float(), nullable=True),
        sa.Column("base_km", sa.Float(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_fare_rules_city")),
        sa.CheckConstraint("kind IN ('slab', 'meter')", name=op.f("ck_fare_rules_kind")),
        sa.CheckConstraint(
            "mode IN ('bus', 'metro', 'train', 'auto', 'taxi', 'cab')", name=op.f("ck_fare_rules_mode")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fare_rules")),
    )
    op.create_index("ix_fare_rules_city_mode", "fare_rules", ["city", "mode"], unique=False)
    op.create_table(
        "gazetteer",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_hi", sa.Text(), nullable=True),
        sa.Column("name_mr", sa.Text(), nullable=True),
        sa.Column("aliases", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_gazetteer_city")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gazetteer")),
    )
    op.create_index(
        "ix_gazetteer_aliases_trgm",
        "gazetteer",
        [sa.literal_column("travel_immutable_array_to_string(aliases) gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index("ix_gazetteer_geom", "gazetteer", ["geom"], unique=False, postgresql_using="gist")
    op.create_index(
        "ix_gazetteer_name_en_trgm",
        "gazetteer",
        [sa.literal_column("name_en gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_gazetteer_name_hi_trgm",
        "gazetteer",
        [sa.literal_column("name_hi gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_gazetteer_name_mr_trgm",
        "gazetteer",
        [sa.literal_column("name_mr gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_table(
        "headways",
        sa.Column("route_id", sa.String(length=64), nullable=False),
        sa.Column("stop_id", sa.String(length=64), nullable=False),
        sa.Column("hour", sa.SmallInteger(), nullable=False),
        sa.Column("day_type", sa.String(length=8), nullable=False),
        sa.Column("median_gap_min", sa.Float(), nullable=False),
        sa.CheckConstraint(
            "day_type IN ('weekday', 'saturday', 'sunday', 'holiday')", name=op.f("ck_headways_day_type")
        ),
        sa.CheckConstraint("hour BETWEEN 0 AND 23", name=op.f("ck_headways_hour")),
        sa.PrimaryKeyConstraint("route_id", "stop_id", "hour", "day_type", name=op.f("pk_headways")),
    )
    op.create_table(
        "holidays_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("city", sa.String(length=8), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("event_flag", sa.String(length=32), server_default="none", nullable=False),
        sa.CheckConstraint(
            "city IS NULL OR city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_holidays_events_city")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holidays_events")),
    )
    op.create_index("ix_holidays_events_date_city", "holidays_events", ["date", "city"], unique=False)
    op.create_table(
        "model_call_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=16), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=True),
        sa.Column("used_stub", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_call_log")),
    )
    op.create_index(
        "ix_model_call_log_model_created_at", "model_call_log", ["model", "created_at"], unique=False
    )
    op.create_index("ix_model_call_log_request_id", "model_call_log", ["request_id"], unique=False)
    op.create_table(
        "osm_features",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_osm_features_city")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_osm_features")),
    )
    op.create_index("ix_osm_features_city_kind", "osm_features", ["city", "kind"], unique=False)
    op.create_index("ix_osm_features_geom", "osm_features", ["geom"], unique=False, postgresql_using="gist")
    op.create_table(
        "route_choices",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("chosen_journey_id", sa.String(length=64), nullable=False),
        sa.Column("rank_position", sa.SmallInteger(), nullable=True),
        sa.Column("weights", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_route_choices")),
    )
    op.create_index("ix_route_choices_request_id", "route_choices", ["request_id"], unique=False)
    op.create_table(
        "routes",
        sa.Column("route_id", sa.String(length=64), nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("short_name", sa.String(length=32), nullable=True),
        sa.Column("mode", sa.String(length=8), nullable=False),
        sa.Column("bus_type", sa.String(length=16), nullable=True),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_routes_city")),
        sa.CheckConstraint("mode IN ('bus', 'metro', 'train')", name=op.f("ck_routes_mode")),
        sa.PrimaryKeyConstraint("route_id", name=op.f("pk_routes")),
    )
    op.create_table(
        "stops",
        sa.Column("stop_id", sa.String(length=64), nullable=False),
        sa.Column("city", sa.String(length=8), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_hi", sa.Text(), nullable=True),
        sa.Column("name_mr", sa.Text(), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("stop_type", sa.String(length=8), server_default="other", nullable=False),
        sa.CheckConstraint("city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_stops_city")),
        sa.CheckConstraint(
            "stop_type IN ('college', 'it_park', 'station', 'other')", name=op.f("ck_stops_stop_type")
        ),
        sa.PrimaryKeyConstraint("stop_id", name=op.f("pk_stops")),
    )
    op.create_index("ix_stops_geom", "stops", ["geom"], unique=False, postgresql_using="gist")
    op.create_index(
        "ix_stops_name_hi_trgm",
        "stops",
        [sa.literal_column("name_hi gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_stops_name_mr_trgm",
        "stops",
        [sa.literal_column("name_mr gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_stops_name_trgm",
        "stops",
        [sa.literal_column("name gin_trgm_ops")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("phone_hash", sa.String(length=128), nullable=False),
        sa.Column("language", sa.String(length=2), server_default="en", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("language IN ('en', 'hi', 'mr')", name=op.f("ck_users_language")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("phone_hash", name=op.f("uq_users_phone_hash")),
    )
    op.create_table(
        "bookings",
        sa.Column("booking_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("journey_id", sa.String(length=64), nullable=False),
        sa.Column("passengers", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("total_cost_inr", sa.Float(), nullable=False),
        sa.Column("qr_payload", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('confirmed', 'cancelled')", name=op.f("ck_bookings_status")),
        sa.CheckConstraint("passengers BETWEEN 1 AND 4", name=op.f("ck_bookings_passengers")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_bookings_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("booking_id", name=op.f("pk_bookings")),
    )
    op.create_index("ix_bookings_request_id", "bookings", ["request_id"], unique=False)
    op.create_index("ix_bookings_user_id", "bookings", ["user_id"], unique=False)
    op.create_table(
        "device_tokens",
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("fcm_token", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_device_tokens_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "fcm_token", name=op.f("pk_device_tokens")),
    )
    op.create_table(
        "plan_requests",
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=True),
        sa.Column("input_type", sa.String(length=8), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=True),
        sa.Column("parsed_request", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("warnings", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "input_type IN ('text', 'voice', 'form')", name=op.f("ck_plan_requests_input_type")
        ),
        sa.CheckConstraint("status IN ('ok', 'clarify', 'error')", name=op.f("ck_plan_requests_status")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_plan_requests_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("request_id", name=op.f("pk_plan_requests")),
    )
    op.create_index("ix_plan_requests_created_at", "plan_requests", ["created_at"], unique=False)
    op.create_index("ix_plan_requests_user_id", "plan_requests", ["user_id"], unique=False)
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("weights", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("max_walk_m", sa.Integer(), server_default="800", nullable=False),
        sa.Column("night_mode", sa.String(length=4), server_default="auto", nullable=False),
        sa.Column("voice_replies", sa.Boolean(), server_default="false", nullable=False),
        sa.CheckConstraint(
            "night_mode IN ('auto', 'on', 'off')", name=op.f("ck_user_preferences_night_mode")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_preferences_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_preferences")),
    )
    op.create_table(
        "alerts",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("booking_id", sa.String(length=32), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("suggested_action", sa.String(length=32), nullable=True),
        sa.Column("read", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.booking_id"],
            name=op.f("fk_alerts_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alerts")),
    )
    op.create_index("ix_alerts_booking_id_read", "alerts", ["booking_id", "read"], unique=False)
    op.create_table(
        "plan_results",
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("journeys", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["plan_requests.request_id"],
            name=op.f("fk_plan_results_request_id_plan_requests"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("request_id", name=op.f("pk_plan_results")),
    )
    op.create_index("ix_plan_results_expires_at", "plan_results", ["expires_at"], unique=False)
    op.create_table(
        "trip_ratings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("booking_id", sa.String(length=32), nullable=False),
        sa.Column("stars", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("stars BETWEEN 1 AND 5", name=op.f("ck_trip_ratings_stars")),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.booking_id"],
            name=op.f("fk_trip_ratings_booking_id_bookings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_ratings")),
    )
    op.create_index("ix_trip_ratings_booking_id", "trip_ratings", ["booking_id"], unique=False)


def downgrade() -> None:
    op.drop_table("trip_ratings")
    op.drop_table("plan_results")
    op.drop_table("alerts")
    op.drop_table("user_preferences")
    op.drop_table("plan_requests")
    op.drop_table("device_tokens")
    op.drop_table("bookings")
    op.drop_table("users")
    op.drop_table("stops")
    op.drop_table("routes")
    op.drop_table("route_choices")
    op.drop_table("osm_features")
    op.drop_table("model_call_log")
    op.drop_table("holidays_events")
    op.drop_table("headways")
    op.drop_table("gazetteer")
    op.drop_table("fare_rules")
    op.drop_table("crowd_feedback")
    op.drop_table("auto_stands")
    op.execute(f"DROP FUNCTION IF EXISTS {ALIASES_FN}(text[])")
    # Extensions stay: other databases objects (spatial_ref_sys, PostGIS image defaults) depend on postgis.
