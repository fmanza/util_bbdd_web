"""Prueba de concepto (AUDIT_CODE): memoria y resultado de la validación y la lectura con ficheros manipulados.

Cada caso corre en su propio subproceso (memoria máxima limpia, y si el núcleo lo mata por memoria, el resto sigue).
Se ejecuta en la imagen ``backend-dev`` con un límite de memoria, p. ej.::

    docker run --rm --memory=1g --memory-swap=1g -v "<repo>/backend:/src/backend" -v "<scripts>:/poc:ro" \\
        -v "<ficheros>:/f" -w /src/backend util_bbdd_web:backend-dev uv run --frozen python /poc/medir_parquet_malo.py /f

Casos: ``check`` = ``check_content`` de la subida (proceso de la API) con ``max_uncompressed`` = 10 MB, y ``iter`` =
``iter_frames`` completo (vista previa y carga en el job). ``pico`` es la memoria máxima del subproceso (``ru_maxrss``)
y ``base`` la que tenía tras importar pandas y pyarrow; ``+`` es la diferencia.
"""

from __future__ import annotations

import json
import resource
import subprocess
import sys
from pathlib import Path

MAX_UNCOMPRESSED = 10 * 1024 * 1024
MAX_ROWS = 1_000_000


def one(path: str, kind: str, op: str) -> None:
    sys.path.insert(0, "/src/backend")
    import pandas  # noqa: F401
    import pyarrow.parquet  # noqa: F401

    from app.domain.uploads.files import ReadOptions, check_content, iter_frames

    base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    result: dict[str, object] = {"base": base}
    try:
        if op == "check":
            check_content(Path(path), kind, max_uncompressed=MAX_UNCOMPRESSED, max_rows=MAX_ROWS)  # type: ignore[arg-type]
            result["resultado"] = "aceptado"
        else:
            rows = sum(len(frame) for frame in iter_frames(Path(path), kind, ReadOptions(), max_rows=MAX_ROWS))  # type: ignore[arg-type]
            result["resultado"] = f"{rows} filas leídas"
    except Exception as exc:  # la prueba quiere ver cualquier error
        first = getattr(exc, "msg", None) or (exc.args[0] if exc.args else None)
        detail = f"{getattr(first, 'key', first)} {dict(getattr(first, 'params', {}) or {})}" if first else ""
        result["resultado"] = f"{type(exc).__name__} {detail}".strip()
    result["pico"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(json.dumps(result, ensure_ascii=False, default=str))


def main() -> None:
    folder = Path(sys.argv[1])
    print(f"{'fichero':28s} {'op':5s} {'base':>5s} {'pico':>6s} {'+':>6s}  resultado")
    for path in sorted(folder.glob("h*")):
        kind = "csv.gz" if path.name.endswith(".csv.gz") else "parquet"
        for op in ("check", "iter"):
            proc = subprocess.run(  # noqa: S603
                [sys.executable, __file__, "uno", str(path), kind, op], capture_output=True, text=True, timeout=600
            )
            if proc.returncode != 0:
                tail = (proc.stderr.strip().splitlines() or [""])[-1][:80]
                print(f"{path.name:28s} {op:5s} {'':>5s} {'':>6s} {'':>6s}  PROCESO MUERTO (código {proc.returncode}) {tail}")
                continue
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            extra = data["pico"] - data["base"]
            print(f"{path.name:28s} {op:5s} {data['base']:>5d} {data['pico']:>6d} {extra:>6d}  {data['resultado']}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "uno":
        one(*sys.argv[2:5])
    else:
        main()
