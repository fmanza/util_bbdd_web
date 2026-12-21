"""Puerta de salida de W-11: carga de 1M de filas desde `.csv.gz` (y `.csv` y Parquet para comparar) en el banco.

Uso (desde ``backend/``, con las URLs del banco en el entorno de la sesión; nunca se imprimen)::

    .venv/Scripts/python ../.ai/sessions/2026-12-21-w11-carga-gz-parquet/scripts/carga_1m.py <carpeta con m1.*> [motor ...]

Recorre el mismo camino que el job: ``check_content`` de la subida, ``iter_frames`` por bloques, vista previa
(``build_bulk_preview``) y carga (``run_bulk``) de la integración, en una tabla nueva ``ubw_w11_carga``.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from sqlalchemy import create_engine, make_url, text

sys.path.insert(0, str(Path.cwd()))

from app.domain.uploads.files import ReadOptions, check_content, iter_frames  # noqa: E402
from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview, run_bulk  # noqa: E402

ROWS = 1_000_000
TABLE = "ubw_w11_carga"
DDL = (
    f"CREATE TABLE {TABLE} (id INTEGER PRIMARY KEY, nombre VARCHAR(40), ciudad VARCHAR(40), importe NUMERIC(12,2), "
    "fecha VARCHAR(10), activo INTEGER, codigo VARCHAR(12), nota VARCHAR(60))"
)
ENGINES = {"postgresql": "UTIL_BBDD_TEST_POSTGRESQL_URL", "mariadb": "UTIL_BBDD_TEST_MARIADB_URL"}
FILES = (("csv.gz", "m1.csv.gz"), ("csv", "m1.csv"), ("parquet", "m1.parquet"))


def conn_params(url: str) -> dict[str, object]:
    parsed = make_url(url)
    return {
        "host": parsed.host, "port": parsed.port, "user": parsed.username, "password": parsed.password,
        "database": parsed.database,
    }  # fmt: skip


def main() -> None:
    folder = Path(sys.argv[1])
    engines = sys.argv[2:] or list(ENGINES)
    for engine_name in engines:
        url = os.environ[ENGINES[engine_name]]
        engine = create_engine(url)
        for kind, name in FILES:
            path = folder / name
            with engine.begin() as con:
                con.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
                con.execute(text(DDL))
            started = time.perf_counter()
            check_content(path, kind, max_uncompressed=300 * 1024 * 1024, max_rows=ROWS)  # type: ignore[arg-type]
            checked = time.perf_counter() - started

            def frames(path: Path = path, kind: str = kind) -> object:
                return iter_frames(path, kind, ReadOptions(), max_rows=ROWS)  # type: ignore[arg-type]

            target = Target(engine_name, conn_params(url), None)
            options = BulkOptions(table=TABLE, operation="insert")
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                (work / "outputs").mkdir()
                (work / "work").mkdir()
                started = time.perf_counter()
                preview = build_bulk_preview(target, frames, options, outputs_dir=work / "outputs", work_dir=work / "work")
                previewed = time.perf_counter() - started
                assert not preview["errors"], preview["errors"]
                started = time.perf_counter()
                result = run_bulk(
                    target, frames, options, expected_structure=preview["structure_hash"],
                    outputs_dir=work / "outputs", expected_rows=preview["rows"],
                )  # fmt: skip
                loaded = time.perf_counter() - started
            with engine.connect() as con:
                count = con.execute(text(f"SELECT COUNT(*) FROM {TABLE}")).scalar_one()
            size_mb = path.stat().st_size / 1024 / 1024
            print(
                f"{engine_name:10s} {kind:8s} {size_mb:5.1f} MB  subida {checked:5.2f} s  vista previa {previewed:6.2f} s"
                f"  carga {loaded:6.2f} s  filas {preview['rows']} → {result['committed']} (tabla {count})",
                flush=True,
            )
            assert count == ROWS
        with engine.begin() as con:
            con.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
        engine.dispose()


if __name__ == "__main__":
    main()
