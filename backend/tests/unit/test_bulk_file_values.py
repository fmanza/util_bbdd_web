"""Hotfix 2026-12-24: lo que se carga es lo que dice el fichero (campos de más, Parquet, números hacia texto y libros
de Excel con celdas muy alejadas), sobre SQLite real."""

from __future__ import annotations

import gzip
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from openpyxl import Workbook

from app.domain.uploads.errors import UploadContentError
from app.domain.uploads.files import Kind, ReadOptions, describe, describe_upload, iter_frames, read_frame
from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview, run_bulk
from app.integrations.util_bbdd.catalog import build_params

BIG = 9007199254740993  # 2^53 + 1: no cabe en un float


def _load(
    tmp_path: Path, file: Path, kind: Kind, ddl: str, rows: list[tuple[Any, ...]], **options: Any
) -> tuple[dict[str, Any], dict[str, Any], list[tuple[Any, ...]]]:
    """Vista previa y carga de ``file`` en la tabla ``t`` recién creada: vista previa, resultado y filas finales."""
    database = tmp_path / "destino.db"
    con = sqlite3.connect(database)
    con.execute(ddl)
    for row in rows:
        con.execute(f"INSERT INTO t VALUES ({','.join('?' * len(row))})", row)
    con.commit()
    target = Target("sqlite", build_params("sqlite", {"database": str(database)}), None)
    bulk = BulkOptions(table="t", **{"operation": "insert", **options})

    def frames() -> Any:
        return iter_frames(file, kind, ReadOptions(), max_rows=100)

    preview = build_bulk_preview(target, frames, bulk, outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")
    result = run_bulk(
        target, frames, bulk, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "out",
        expected_matches=preview["matches"], expected_rows=preview["rows"],
    )  # fmt: skip
    final = con.execute("SELECT * FROM t ORDER BY 1").fetchall()
    con.close()
    return preview, result, final


def _xlsx(path: Path, *rows: list[Any]) -> Path:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    return path


# --- CSV con más campos que la cabecera ---------------------------------------------------------------------------


@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize(
    "text",
    [
        "id,importe\n1,10,50\n2,11,75\n",  # decimales con coma en un CSV separado por comas
        "id;nombre;ciudad\n1;Ana;Lugo;\n2;Luis;Vigo;\n",  # separador sobrante al final de cada fila
        "id,importe\n1,2,3,4\n",  # dos campos de más: pandas haría un índice múltiple
    ],
)
def test_a_csv_with_more_fields_than_its_header_is_rejected(tmp_path: Path, text: str, compressed: bool) -> None:
    """pandas tomaba la primera columna como índice y todo se corría: un borrado de los ids 1 y 2 borraba el 10 y el
    11, con la carga verificada."""
    kind: Kind = "csv.gz" if compressed else "csv"
    path = tmp_path / f"f.{kind}"
    path.write_bytes(gzip.compress(text.encode()) if compressed else text.encode())
    options = ReadOptions(delimiter=";" if ";" in text else ",")

    for read in (
        lambda: describe(path, kind, options),
        lambda: read_frame(path, kind, options, max_rows=10),
        lambda: list(iter_frames(path, kind, options, max_rows=10)),
    ):
        with pytest.raises(UploadContentError) as raised:
            read()
        assert raised.value.detail and raised.value.detail.key == "uploads.csv_extra_fields"


def test_an_extra_field_after_the_first_row_is_rejected_too(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_text("id,importe\n1,10\n2,11,75\n", encoding="utf-8")

    with pytest.raises(UploadContentError):
        list(iter_frames(path, "csv", ReadOptions(), max_rows=10))


def test_a_quoted_decimal_comma_is_not_an_extra_field(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_text('id,importe\n1,"10,50"\n', encoding="utf-8")

    (frame,) = iter_frames(path, "csv", ReadOptions(), max_rows=10)

    assert frame.to_dict("records") == [{"id": "1", "importe": "10,50"}]


# --- cabeceras con nombres repetidos (util_bbdd 11.2.0 los deja repetidos) ----------------------------------------


@pytest.mark.parametrize("kind", ["csv", "csv.gz", "xlsx"])
@pytest.mark.parametrize("second", ["nombre", " nombre "])
def test_repeated_header_names_can_be_loaded_separately(tmp_path: Path, kind: Kind, second: str) -> None:
    path = tmp_path / f"f.{kind}"
    if kind == "xlsx":
        _xlsx(path, ["id", "nombre", second], [1, "Ana", "Lugo"])
    else:
        text = f"id,nombre,{second}\n1,Ana,Lugo\n".encode()
        path.write_bytes(gzip.compress(text) if kind == "csv.gz" else text)

    info = describe(path, kind, ReadOptions())

    assert info["columns"] == ["id", "nombre", "nombre.1"] and info["renamed_columns"] == ["nombre.1"]
    preview, result, final = _load(
        tmp_path, path, kind, "CREATE TABLE t (id INTEGER PRIMARY KEY, nombre TEXT, ciudad TEXT)", [],
        mapping={"id": "id", "nombre": "nombre", "nombre.1": "ciudad"},
    )  # fmt: skip
    assert preview["errors"] == [] and result["committed"] == 1 and final == [(1, "Ana", "Lugo")]


def test_a_repeated_name_that_is_not_loaded_is_listed_as_ignored(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_text("id,nombre,nombre\n1,Ana,Lugo\n", encoding="utf-8")

    preview, _, final = _load(tmp_path, path, "csv", "CREATE TABLE t (id INTEGER PRIMARY KEY, nombre TEXT)", [])

    assert preview["ignored_columns"] == ["nombre.1"] and final == [(1, "Ana")]


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["a", "b"], ["a", "b"]),
        (["a", "a", "a"], ["a", "a.1", "a.2"]),
        (["a", "a", "a.1"], ["a", "a.2", "a.1"]),  # el nombre real del fichero no cambia
        (["a.1", "a", "a", "a.1"], ["a.1", "a", "a.2", "a.1.1"]),
    ],
)
def test_unique_names(names: list[str], expected: list[str]) -> None:
    from app.domain.uploads.files import _unique_names

    assert _unique_names(names) == expected


# --- Parquet ------------------------------------------------------------------------------------------------------


def test_parquet_integers_with_nulls_keep_every_digit(tmp_path: Path) -> None:
    path = tmp_path / "f.parquet"
    pq.write_table(pa.table({"id": [1, 2, 3], "n": pa.array([BIG, None, -BIG], pa.int64())}), path)

    preview, result, rows = _load(tmp_path, path, "parquet", "CREATE TABLE t (id INTEGER PRIMARY KEY, n BIGINT)", [])

    assert rows == [(1, BIG), (2, None), (3, -BIG)] and result["verified"] is True
    assert preview["sample"] == [["1", str(BIG)], ["2", None], ["3", str(-BIG)]]
    assert describe(path, "parquet", ReadOptions())["sample"][1] == ["2", None]


@pytest.mark.parametrize(
    ("ids", "stored"),
    [([101, 205, 207], True), ([1, 2, 3], False), ([10, 20, 30], False)],  # equiespaciados: solo en los metadatos
)
def test_parquet_written_by_pandas_keeps_its_named_index_and_nullable_integers(
    tmp_path: Path, ids: list[int], stored: bool
) -> None:
    path = tmp_path / "f.parquet"
    frame = pd.DataFrame({"cliente": ids, "n": pd.array([BIG, None, 7], dtype="Int64")}).set_index("cliente")
    frame.to_parquet(path)

    _, _, rows = _load(tmp_path, path, "parquet", "CREATE TABLE t (cliente INTEGER, n BIGINT)", [])
    chunks = list(iter_frames(path, "parquet", ReadOptions(), max_rows=10, chunk_rows=2))

    assert ("cliente" in pq.read_schema(path).names) is stored
    assert sorted(describe(path, "parquet", ReadOptions())["columns"]) == ["cliente", "n"]
    assert rows == list(zip(ids, [BIG, None, 7], strict=True))
    assert [int(v) for c in chunks for v in c["cliente"]] == ids


def test_parquet_range_that_does_not_match_the_rows_is_ignored(tmp_path: Path) -> None:
    """Los metadatos los escribe quien hace el fichero."""
    path = tmp_path / "f.parquet"
    pd.DataFrame({"n": [5, 6]}, index=pd.RangeIndex(1, 3, name="id")).to_parquet(path)
    table = pq.read_table(path)
    text = table.schema.metadata[b"pandas"].replace(b'"stop": 3', b'"stop": 900')
    pq.write_table(table.replace_schema_metadata({b"pandas": text}), path)

    assert b'"stop": 900' in text
    assert describe(path, "parquet", ReadOptions())["columns"] == ["n"]


def test_parquet_unnamed_pandas_index_is_still_not_a_column(tmp_path: Path) -> None:
    path = tmp_path / "f.parquet"
    frame = pd.DataFrame({"id": [1, 2, 3, 4]})
    frame[frame["id"] != 3].to_parquet(path)  # filtrar deja un índice que no es un rango
    empty = tmp_path / "vacio.parquet"
    pq.write_table(pq.read_table(path).slice(0, 0), empty)

    assert "__index_level_0__" in pq.read_schema(path).names  # pyarrow sí lo escribe
    assert "__index_level_0__" in pq.read_schema(empty).names
    assert describe(path, "parquet", ReadOptions())["columns"] == ["id"]
    assert [list(c.columns) for c in iter_frames(path, "parquet", ReadOptions(), max_rows=9)] == [["id"]]
    assert [list(c.columns) for c in iter_frames(empty, "parquet", ReadOptions(), max_rows=9)] == [["id"]]


# --- números hacia columnas de texto ------------------------------------------------------------------------------


def test_excel_numbers_load_into_a_text_column(tmp_path: Path) -> None:
    """La vista previa fallaba con ``CompileError`` al escribir el SQL: un código postal no se podía cargar."""
    path = _xlsx(tmp_path / "f.xlsx", ["id", "cod"], [1, 28001], [2, None], [3, 10.5], [4, "A-7"])

    preview, result, rows = _load(
        tmp_path, path, "xlsx", "CREATE TABLE t (id INTEGER PRIMARY KEY, cod VARCHAR(20))", []
    )

    assert rows == [(1, "28001"), (2, None), (3, "10.5"), (4, "A-7")] and result["verified"] is True
    assert preview["errors"] == [] and preview["sample"][0] == ["1", "28001"]


def test_an_excel_integer_column_with_blanks_has_no_decimals_as_text(tmp_path: Path) -> None:
    path = _xlsx(tmp_path / "f.xlsx", ["id", "cod"], [1, 28001], [2, None])  # con huecos, pandas lee 28001.0

    _, _, rows = _load(tmp_path, path, "xlsx", "CREATE TABLE t (id INTEGER PRIMARY KEY, cod TEXT)", [])

    assert rows == [(1, "28001"), (2, None)]


def test_a_numeric_key_matches_a_text_primary_key(tmp_path: Path) -> None:
    """El recuento de coincidencias y el borrado usan el mismo texto que se habría insertado."""
    path = _xlsx(tmp_path / "f.xlsx", ["cod"], [28001], [28002])

    preview, _, rows = _load(
        tmp_path, path, "xlsx", "CREATE TABLE t (cod VARCHAR(20) PRIMARY KEY, n INTEGER)",
        [("28001", 1), ("28002", 2), ("28003", 3)], operation="delete",
    )  # fmt: skip

    assert preview["matches"] == 2 and rows == [("28003", 3)]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (np.int64(7), np.int64(7)),  # los enteros los convierte util_bbdd (11.2.0)
        (BIG, BIG),
        (28001.0, "28001"),
        (1e-7, "0.0000001"),  # sin notación científica
        (np.float32(0.1), "0.1"),
        (Decimal("1.50"), "1.50"),
        (float("inf"), float("inf")),  # no es un número que escribir: decide el motor
        (True, True),
        ("01234", "01234"),
        (None, None),
    ],
)
def test_number_as_text(value: object, expected: object) -> None:
    from app.integrations.util_bbdd.bulk import _number_text

    result = _number_text(value)

    assert result == expected and type(result) is type(expected)


def test_a_repeated_column_name_does_not_break_the_preview(tmp_path: Path) -> None:
    from app.integrations.util_bbdd.bulk import _texts

    frame = pd.DataFrame([[1.0, 2.0, 3.0]], columns=["a", "a", "b"])

    texts = _texts(frame, {"text_columns": ["a", "b"]})

    assert texts.values.tolist() == [[1, 2, "3"]] and frame.values.tolist() == [[1, 2, 3]]


# --- libro de Excel con celdas muy alejadas -----------------------------------------------------------------------


def test_a_workbook_with_distant_cells_does_not_kill_the_process(tmp_path: Path) -> None:
    """calamine reserva el rectángulo entre la primera y la última celda (549 GB aquí) y aborta el proceso que lee."""
    book = Workbook()
    book.active["A1"] = "id"
    book.active["XFD1048576"] = 1
    path = tmp_path / "f.xlsx"
    book.save(path)

    with pytest.raises(UploadContentError) as raised:
        describe_upload(path, "xlsx", ReadOptions())

    assert raised.value.detail and raised.value.detail.key == "uploads.workbook_too_large"


def test_describe_upload_is_describe(tmp_path: Path) -> None:
    path = _xlsx(tmp_path / "f.xlsx", ["id", "n"], [1, "ana"])
    csv = tmp_path / "f.csv"
    csv.write_text("id\n1\n", encoding="utf-8")

    assert describe_upload(path, "xlsx", ReadOptions()) == describe(path, "xlsx", ReadOptions())
    assert describe_upload(csv, "csv", ReadOptions()) == describe(csv, "csv", ReadOptions())
    with pytest.raises(UploadContentError) as raised:
        describe_upload(path, "xlsx", ReadOptions(sheet="Otra"))
    assert raised.value.detail and raised.value.detail.key == "uploads.missing_sheet"  # el motivo llega del hijo
