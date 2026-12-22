"""Ejecuciones guardadas por proyecto (``run_presets``, M2 de las mejoras opcionales).

Tabla nueva, sin tocar las existentes. La bajada la borra.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-22
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_presets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name=op.f("fk_run_presets_project_id_projects"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_run_presets_created_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_run_presets")),
        sa.UniqueConstraint("project_id", "name", name="uq_run_presets_project_id_name"),
    )
    op.create_index(op.f("ix_run_presets_project_id"), "run_presets", ["project_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_run_presets_project_id"), table_name="run_presets")
    op.drop_table("run_presets")
