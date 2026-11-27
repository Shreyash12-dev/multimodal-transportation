"""bookings: journey snapshot for tickets, trip history and monitoring, additive.

Revision ID: 0004_booking_journey
Revises: 0003_refresh_tokens
Create Date: 2026-11-27

plan_results expires after 24 h, but a booking needs its journey longer: the app's trip timeline (S13) and
history (S15), and the monitoring agent (which routes and trips the booking rides, its arrival and the user's
deadline). The journey is copied at booking time. route_ids / trip_ids are GIN-indexed for "active bookings on
route X".
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_booking_journey"
down_revision: str | None = "0003_refresh_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("journey", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column(
        "bookings",
        sa.Column("route_ids", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    op.add_column(
        "bookings",
        sa.Column("trip_ids", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    op.add_column("bookings", sa.Column("arrive_by", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bookings", sa.Column("city", sa.String(length=8), nullable=True))
    op.create_index("ix_bookings_route_ids", "bookings", ["route_ids"], unique=False, postgresql_using="gin")
    op.create_index("ix_bookings_valid_to", "bookings", ["valid_to"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_bookings_valid_to", table_name="bookings")
    op.drop_index("ix_bookings_route_ids", table_name="bookings")
    for column in ("city", "arrive_by", "trip_ids", "route_ids", "journey"):
        op.drop_column("bookings", column)
