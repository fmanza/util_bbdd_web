"""Límites administrables del explorador y de las pruebas de conexión (ADR-018).

Parten de ``UBW_QUERY_TIMEOUT_SECONDS``, ``UBW_QUERY_MAX_ROWS``, ``UBW_METADATA_TIMEOUT_SECONDS`` y
``UBW_CONNECTION_TEST_TIMEOUT``; un admin con ``runs.admin`` los cambia desde la web (Administración › Límites de las
ejecuciones) y se aplican sin reiniciar.
"""

from __future__ import annotations

from typing import Annotated, Final

from pydantic import Field, TypeAdapter

from app.domain.setting_groups import SettingGroup

QueryTimeout = Annotated[float, Field(ge=1, le=600, description="Segundos de una query nombrada o de SQL libre")]
QueryMaxRows = Annotated[int, Field(ge=1, le=10_000, description="Filas máximas que devuelve una query")]
MetadataTimeout = Annotated[float, Field(ge=1, le=1800, description="Segundos de lectura de schemas, snapshot o DDL")]
ConnectionTestTimeout = Annotated[float, Field(ge=1, le=120, description="Segundos de una prueba de conexión")]

EXPLORER: Final = SettingGroup(
    "explorer",
    {
        "query_timeout_seconds": TypeAdapter(QueryTimeout),
        "query_max_rows": TypeAdapter(QueryMaxRows),
        "metadata_timeout_seconds": TypeAdapter(MetadataTimeout),
        "connection_test_timeout": TypeAdapter(ConnectionTestTimeout),
    },
)
