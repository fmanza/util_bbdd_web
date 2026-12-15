"""Oracle con ``oracle_client_path``: modo ``thick``, el efectivo en util_bbdd 7.x (corrige la 0018).

En 7.x ``OracleConnection.connect`` y el pool iniciaban el Instant Client con solo ``oracle_client_path`` («modo
legacy»), aunque ``oracle_thick_mode`` faltara o fuera ``False``. util_bbdd 8.0.0 solo lo inicia con
``oracle_client_mode='thick'``, y la 0018 (copia de ``migrate_conn_params`` 8.0.0) dejaba esas conexiones sin modo o
en ``thin``: pasaban en silencio a thin, que no conecta con servidores que exigen el cliente thick. util_bbdd 8.0.1
corrige ``migrate_conn_params`` igual.

Esta migración pone ``oracle_client_mode='thick'`` en las conexiones Oracle con ruta y sin modo o con ``thin``: en 8.0
la ruta no sirve en thin, así que esa combinación solo sale de la 0018. Solo registra recuentos (log y una fila de
``audit_log`` de sistema), sin valores ni nombres. La bajada no hace nada: en 7.x, con la ruta, ``thick`` y ``thin``
daban el mismo modo.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-15
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_logger = logging.getLogger("alembic.runtime.migration")
_connections = sa.table(
    "connections",
    sa.column("id", sa.Integer()),
    sa.column("db_type", sa.String()),
    sa.column("params", sa.JSON()),
)
_audit_log = sa.table(
    "audit_log",
    sa.column("ts", sa.DateTime()),
    sa.column("actor_user_id", sa.Integer()),
    sa.column("actor_name", sa.String()),
    sa.column("action", sa.String()),
    sa.column("outcome", sa.String()),
    sa.column("target_type", sa.String()),
    sa.column("target_id", sa.String()),
    sa.column("ip", sa.String()),
    sa.column("details", sa.JSON()),
)
AUDIT_ACTION = "connection.params_migrate"


def effective_client_mode(db_type: str, params: Mapping[str, Any]) -> dict[str, Any] | None:
    """``params`` con ``oracle_client_mode='thick'`` si 7.x usaba el cliente thick y no lo dicen; si no, ``None``."""
    if db_type != "oracle":
        return None
    path = params.get("oracle_client_path")
    if not (isinstance(path, str) and path.strip()) or params.get("oracle_client_mode") == "thick":
        return None
    return {**params, "oracle_client_mode": "thick"}


def upgrade() -> None:
    bind = op.get_bind()
    fixed = 0
    for connection_id, db_type, params in bind.execute(
        sa.select(_connections.c.id, _connections.c.db_type, _connections.c.params)
    ).all():
        if isinstance(params, str):
            params = json.loads(params)
        if not isinstance(params, dict) or (new := effective_client_mode(str(db_type), params)) is None:
            continue
        bind.execute(sa.update(_connections).where(_connections.c.id == connection_id).values(params=new))
        fixed += 1
    _logger.info("Conexiones Oracle con la ruta del cliente pasadas a thick: %d", fixed)
    if fixed:
        bind.execute(
            sa.insert(_audit_log).values(
                ts=datetime.now(UTC).replace(tzinfo=None),  # como UTCDateTime: UTC sin zona
                actor_user_id=None,
                actor_name="system",
                action=AUDIT_ACTION,
                outcome="success",
                target_type="connection",
                target_id=None,
                ip=None,
                details={
                    "util_bbdd": "8.0.1",
                    "connections": {"oracle": fixed},
                    "notes": {"oracle.ORACLE_CLIENT_MODE_EFFECTIVE": fixed},
                },
            )
        )


def downgrade() -> None:
    """Sin cambios: en 7.x (bajada de la 0018), con ``oracle_client_path`` el modo era thick con o sin la marca."""
