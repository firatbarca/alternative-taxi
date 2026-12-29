"""Initial schema: user preferences, TTL cache, and anonymous fare calibrations.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-28 22:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("profile_key", sa.String(length=64), nullable=False),
        sa.Column("preferred_providers_json", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("sort_by", sa.String(length=32), nullable=False),
        sa.Column("display_currency", sa.String(length=3), nullable=False),
        sa.Column("distance_unit", sa.String(length=4), nullable=False),
        sa.Column("home_address_enc", sa.Text(), nullable=True),
        sa.Column("work_address_enc", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile_key"),
    )

    op.create_table(
        "ttl_cache",
        sa.Column("cache_key", sa.String(length=128), nullable=False),
        sa.Column("namespace", sa.String(length=32), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index("ix_ttl_cache_namespace", "ttl_cache", ["namespace"], unique=False)
    op.create_index("ix_ttl_cache_expires_at", "ttl_cache", ["expires_at"], unique=False)

    op.create_table(
        "fare_calibrations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("city_slug", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("origin_geohash", sa.String(length=12), nullable=False),
        sa.Column("destination_geohash", sa.String(length=12), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("duration_min", sa.Float(), nullable=False),
        sa.Column("paid_amount", sa.String(length=32), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("observed_hour_utc", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fare_calibrations_city_slug", "fare_calibrations", ["city_slug"], unique=False)
    op.create_index("ix_fare_calibrations_provider_id", "fare_calibrations", ["provider_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_fare_calibrations_provider_id", table_name="fare_calibrations")
    op.drop_index("ix_fare_calibrations_city_slug", table_name="fare_calibrations")
    op.drop_table("fare_calibrations")
    op.drop_index("ix_ttl_cache_expires_at", table_name="ttl_cache")
    op.drop_index("ix_ttl_cache_namespace", table_name="ttl_cache")
    op.drop_table("ttl_cache")
    op.drop_table("user_preferences")
