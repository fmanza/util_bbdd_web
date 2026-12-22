"""Origen y destino SQLite del volcado «mediano» (sesión 2026-12-22-worker-mem-limit).

Uso::

    python gen_volcado.py <dir>

``volcado_origen.db``: 20 tablas ``d00``…``d19`` de 100 000 filas (FK a la anterior) y ``lob`` con 50 000 filas de
``TEXT`` de 10 KB (unos 500 MB). ``volcado_destino.db``: las mismas tablas vacías. Imprime el DDL de PostgreSQL de las
mismas tablas en ``volcado_pg.sql`` (schema ``ubw_mem``) para el volcado hacia el banco.
"""

from __future__ import annotations

import random
import sqlite3
import sys
from pathlib import Path

TABLES = 20
ROWS = 100_000
LOB_ROWS = 50_000
LOB_BYTES = 10 * 1024


def ddl(i: int) -> str:
    fk = f", padre_id INTEGER REFERENCES d{i - 1:02d}(id)" if i else ""
    return (
        f"CREATE TABLE d{i:02d} (id INTEGER PRIMARY KEY, nombre VARCHAR(60), ciudad VARCHAR(40), importe NUMERIC(12,2),"
        f" fecha DATE, nota VARCHAR(200){fk})"
    )


LOB_DDL = "CREATE TABLE lob (id INTEGER PRIMARY KEY, titulo VARCHAR(100), cuerpo TEXT)"


def main() -> None:
    out = Path(sys.argv[1])
    rnd = random.Random(11)
    for name, fill in (("volcado_origen.db", True), ("volcado_destino.db", False)):
        path = out / name
        path.unlink(missing_ok=True)
        db = sqlite3.connect(path)
        for i in range(TABLES):
            db.execute(ddl(i))
            if fill:
                rows = (
                    (r, f"Nombre {r}", f"Ciudad {r % 50}", round(rnd.uniform(0, 1e5), 2), "2024-01-15",
                     "x" * rnd.randint(20, 200), *((r,) if i else ()))
                    for r in range(1, ROWS + 1)
                )  # fmt: skip
                db.executemany(f"INSERT INTO d{i:02d} VALUES ({', '.join('?' * (7 if i else 6))})", rows)
        db.execute(LOB_DDL)
        if fill:
            block = "".join(rnd.choice("abcdefghij ") for _ in range(LOB_BYTES))
            db.executemany(
                "INSERT INTO lob VALUES (?, ?, ?)",
                ((r, f"Documento {r}", block[r % 100 :] + block[: r % 100]) for r in range(1, LOB_ROWS + 1)),
            )
        db.commit()
        db.close()
        print(f"{name}: {path.stat().st_size / 2**20:.0f} MB")
    sql = ["CREATE SCHEMA IF NOT EXISTS ubw_mem;"]
    sql += [ddl(i).replace("CREATE TABLE d", "CREATE TABLE ubw_mem.d").replace("REFERENCES d", "REFERENCES ubw_mem.d")
            + ";" for i in range(TABLES)]  # fmt: skip
    sql.append(LOB_DDL.replace("TABLE lob", "TABLE ubw_mem.lob") + ";")
    (out / "volcado_pg.sql").write_bytes(("\n".join(sql) + "\n").encode())


if __name__ == "__main__":
    main()
