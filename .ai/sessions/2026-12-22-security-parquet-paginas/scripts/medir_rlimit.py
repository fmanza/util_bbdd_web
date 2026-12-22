"""Prueba de concepto de M-1: ``check_content`` con un tope de memoria del proceso (``setrlimit``).

Comprueba si el tope frena la bomba de H-1 con un error capturable (sin que el núcleo mate el proceso) y si un Parquet
legítimo de 1M de filas (como el de W-11: 8 columnas) cabe. Cada caso, en su propio subproceso::

    python medir_rlimit.py <carpeta con h1_bomba_zstd.parquet>

Con ``max_uncompressed`` = 300 MB (el valor por defecto de ``upload_max_uncompressed_mb``).
"""

from __future__ import annotations

import json
import resource
import subprocess
import sys
from pathlib import Path

MB = 1024 * 1024
LIMITS = [("sin tope", None, 0), ("RLIMIT_AS", "RLIMIT_AS", 1024), ("RLIMIT_AS", "RLIMIT_AS", 2048),
          ("RLIMIT_DATA", "RLIMIT_DATA", 768), ("RLIMIT_DATA", "RLIMIT_DATA", 1024)]  # fmt: skip


def legit(path: Path) -> None:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    n = 1_000_000
    rng = np.random.default_rng(1)
    table = pa.table({
        "id": np.arange(n), "a": rng.integers(0, 10**9, n), "b": rng.random(n), "c": rng.random(n),
        "nombre": [f"nombre {i % 50_000}" for i in range(n)], "texto": [f"texto aleatorio {i}" for i in range(n)],
        "codigo": [f"C{i % 997:04d}" for i in range(n)], "fecha": pa.array(np.arange(n), pa.timestamp("s")),
    })  # fmt: skip
    pq.write_table(table, path, compression="snappy", row_group_size=100_000)


def one(path: str, name: str | None, limit_mb: int) -> None:
    if name:
        limit = limit_mb * MB
        resource.setrlimit(getattr(resource, name), (limit, limit))
    sys.path.insert(0, "/src/backend")
    result: dict[str, object] = {}
    try:
        from app.domain.uploads.files import check_content

        check_content(Path(path), "parquet", max_uncompressed=300 * MB, max_rows=1_000_000)
        result["resultado"] = "aceptado"
    except BaseException as exc:
        first = exc.args[0] if exc.args else None
        result["resultado"] = f"{type(exc).__name__} {getattr(first, 'key', first)} {getattr(first, 'params', '')}"
    result["pico"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(json.dumps(result, default=str))


def main() -> None:
    folder = Path(sys.argv[1])
    good = folder / "_legitimo_1m.parquet"
    if not good.exists():
        legit(good)
    files = [good, folder / "h1_bomba_zstd.parquet"]
    print(f"{'tope':18s} {'fichero':24s} {'pico':>6s}  resultado")
    for label, name, limit_mb in LIMITS:
        for path in files:
            proc = subprocess.run(  # noqa: S603
                [sys.executable, __file__, "uno", str(path), name or "", str(limit_mb)],
                capture_output=True, text=True, timeout=600,
            )  # fmt: skip
            tope = f"{label} {limit_mb} MB" if name else label
            if proc.returncode != 0:
                tail = (proc.stderr.strip().splitlines() or [""])[-1][:90]
                print(f"{tope:18s} {path.name:24s} {'':>6s}  PROCESO MUERTO ({proc.returncode}) {tail}")
                continue
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            print(f"{tope:18s} {path.name:24s} {data['pico']:>6d}  {data['resultado']}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "uno":
        one(sys.argv[2], sys.argv[3] or None, int(sys.argv[4]))
    else:
        main()
