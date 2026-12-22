"""Ficheros de la carga para la medición de memoria del worker (sesión 2026-12-22-worker-mem-limit).

Uso (desde ``backend/``)::

    uv run --frozen python ../.ai/sessions/2026-12-22-worker-mem-limit/scripts/gen_datos.py ../build/mem/datos

Escribe ``m1.csv``, ``m1.csv.gz``, ``m1.parquet`` (SNAPPY) y ``m1.xlsx`` con 1M de filas y el esquema de W-11
(8 columnas, textos), y ``tope.xlsx``: las filas de ``m1.xlsx`` que caben en algo menos de 300 MB descomprimidos
(con 1M de filas el libro ocupa 440 MB; ``upload_max_uncompressed_mb`` por defecto es 300). Determinista (semilla fija).
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import Workbook

ROWS = 1_000_000
LIMIT = 300 * 1024 * 1024
CITIES = ["Madrid", "Sevilla", "Valencia", "Bilbao", "Zaragoza", "Málaga", "Murcia", "Palma", "Vigo", "Gijón"]


def frame(nota_len: int, rows: int = ROWS) -> pd.DataFrame:
    ROWS = rows  # noqa: N806
    rng = np.random.default_rng(42)
    ids = np.arange(1, ROWS + 1)
    letters = np.array(list("abcdefghijklmnopqrstuvwxyz"))
    base = "".join(rng.choice(letters, size=4096))
    starts = rng.integers(0, 4096 - nota_len, size=ROWS)
    return pd.DataFrame({
        "id": ids,
        "nombre": [f"Cliente {i:07d}" for i in ids],
        "ciudad": np.array(CITIES)[rng.integers(0, len(CITIES), size=ROWS)],
        "importe": np.round(rng.uniform(0, 100_000, size=ROWS), 2),
        "fecha": pd.to_datetime("2020-01-01") + pd.to_timedelta(rng.integers(0, 2000, size=ROWS), unit="D"),
        "activo": rng.integers(0, 2, size=ROWS),
        "codigo": [f"C{i:011d}" for i in ids],
        "nota": [base[s : s + nota_len] for s in starts],
    }).assign(fecha=lambda d: d["fecha"].dt.strftime("%Y-%m-%d"))


def write_xlsx(df: pd.DataFrame, path: Path) -> int:
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("datos")
    ws.append(list(df.columns))
    for row in df.itertuples(index=False):
        ws.append(list(row))
    wb.save(path)
    with zipfile.ZipFile(path) as zf:
        return sum(i.file_size for i in zf.infolist())


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    df = frame(40)
    df.to_csv(out / "m1.csv", index=False)
    df.to_csv(out / "m1.csv.gz", index=False, compression="gzip")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), out / "m1.parquet", compression="snappy",
                   row_group_size=100_000)  # fmt: skip
    size = write_xlsx(df, out / "m1.xlsx")
    print(f"m1.xlsx: {size / 2**20:.0f} MB descomprimido")
    # tope.xlsx: las filas que caben en el 97 % del tope descomprimido (m1.xlsx ya lo supera con 1M filas)
    rows = int(ROWS * LIMIT * 0.97 / size)
    size = write_xlsx(frame(40, rows), out / "tope.xlsx")
    print(f"tope.xlsx: {rows} filas, {size / 2**20:.0f} MB descomprimido")
    for f in sorted(out.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 2**20:.1f} MB")


if __name__ == "__main__":
    main()
