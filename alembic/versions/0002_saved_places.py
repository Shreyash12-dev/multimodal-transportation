"""saved_places: a user's saved places (college, home, work ...), additive.

Revision ID: 0002_saved_places
Revises: 0001_initial
Create Date: 2026-11-27

Lets the Conversation agent resolve "reach college" to the user's saved college (acceptance demo: college = COEP).
User-owned rows cascade on user delete (Delete my data).
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa

from alembic import op

revision: str = "0002_saved_places"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saved_places",
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=32), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("city", sa.String(length=8), nullable=True),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "city IS NULL OR city IN ('pune', 'mumbai', 'nashik')", name=op.f("ck_saved_places_city")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_saved_places_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "label", name=op.f("pk_saved_places")),
    )


def downgrade() -> None:
    op.drop_table("saved_places")
