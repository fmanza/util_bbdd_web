"""Esquema SQLite grande para documentación, grafo y comparación (sesión 2026-12-22-worker-mem-limit).

Uso::

    python gen_esquema.py <fichero.db> <N> [--v2]

N tablas ``t0000``… (PK, UNIQUE, FK a la anterior y a ``t0000``, índice secundario, de 8 a 15 columnas), N/10 vistas y
10 filas por tabla. Con ``--v2`` cambia un 10 % de las tablas (columna nueva, índice quitado, tipo distinto) para la
comparación. Determinista.
"""

from __future__ import annotations

import random
import sqlite3
import sys
from pathlib import Path

TYPES = ["INTEGER", "TEXT", "VARCHAR(80)", "NUMERIC(12,2)", "DATE", "REAL", "BOOLEAN"]


def main() -> None:
    path, n, v2 = Path(sys.argv[1]), int(sys.argv[2]), "--v2" in sys.argv
    path.unlink(missing_ok=True)
    rnd = random.Random(7)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = OFF")
    for i in range(n):
        name = f"t{i:04d}"
        changed = v2 and i % 10 == 3
        extra = [(f"c{j:02d}_{name}", rnd.choice(TYPES)) for j in range(rnd.randint(4, 11))]
        if changed:
            extra[0] = (extra[0][0], "TEXT" if extra[0][1] != "TEXT" else "INTEGER")
            extra.append((f"nueva_{name}", "VARCHAR(30)"))
        cols = ["id INTEGER PRIMARY KEY", "codigo VARCHAR(20) NOT NULL UNIQUE", "nombre VARCHAR(100)"]
        cols += [f"{c} {t}" for c, t in extra]
        fks = []
        if i > 0:
            cols += ["padre_id INTEGER", "raiz_id INTEGER"]
            fks = [f"FOREIGN KEY (padre_id) REFERENCES t{i - 1:04d}(id)", "FOREIGN KEY (raiz_id) REFERENCES t0000(id)"]
        db.execute(f"CREATE TABLE {name} ({', '.join(cols + fks)})")
        if not changed:
            db.execute(f"CREATE INDEX ix_{name}_nombre ON {name}(nombre)")
        for r in range(1, 11):
            values = [r, f"{name}-{r}", f"Nombre {r}"] + [None] * len(extra) + ([r, 1] if i > 0 else [])
            db.execute(f"INSERT INTO {name} VALUES ({', '.join('?' * len(values))})", values)
    for k in range(n // 10):
        a, b = f"t{k * 10:04d}", f"t{k * 10 + 1:04d}"
        db.execute(f"CREATE VIEW v{k:04d} AS SELECT a.id, a.nombre, b.codigo FROM {a} a JOIN {b} b ON b.padre_id = a.id")
    db.commit()
    db.close()
    print(f"{path.name}: {n} tablas, {n // 10} vistas, {path.stat().st_size / 2**20:.1f} MB")


if __name__ == "__main__":
    main()
