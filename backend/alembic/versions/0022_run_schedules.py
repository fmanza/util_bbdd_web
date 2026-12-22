"""Ejecuciones programadas (M3): tabla ``run_schedules`` y ``runs.schedule_name``.

Tabla nueva y una columna que admite nulos, con ``ALTER TABLE ... ADD COLUMN``, sin recrear ``runs``. La bajada las
borra: las ejecuciones que lanzó una programación se conservan.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("preset_id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("time", sa.String(length=5), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=True),
        sa.Column("day", sa.Integer(), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_run_id", sa.String(length=26), nullable=True),
        sa.Column("last_error", sa.JSON(), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('daily', 'weekly', 'monthly')", name=op.f("ck_run_schedules_kind")),
        sa.ForeignKeyConstraint(
            ["preset_id"], ["run_presets.id"], name=op.f("fk_run_schedules_preset_id_run_presets"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_run_schedules_owner_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["last_run_id"], ["runs.id"], name=op.f("fk_run_schedules_last_run_id_runs"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_run_schedules")),
        sa.UniqueConstraint("preset_id", name=op.f("uq_run_schedules_preset_id")),
    )
    op.create_index(op.f("ix_run_schedules_next_run_at"), "run_schedules", ["next_run_at"])
    op.execute("ALTER TABLE runs ADD COLUMN schedule_name VARCHAR(100)")


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP COLUMN schedule_name")
    op.drop_index(op.f("ix_run_schedules_next_run_at"), table_name="run_schedules")
    op.drop_table("run_schedules")
