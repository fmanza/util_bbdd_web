"""W-11: ``.csv.gz`` y Parquet en la carga bulk (tipo por extensión, contenido real, topes y lectura por bloques)."""

from __future__ import annotations

import datetime as dt
import gzip
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.domain.uploads.errors import UploadContentError, UploadTypeError
from app.domain.uploads.files import ReadOptions, check_content, describe, iter_frames, kind_for, parse_kind, read_frame

MB = 1024 * 1024


def _gz(tmp_path: Path, data: bytes, name: str = "f.csv.gz") -> Path:
    path = tmp_path / name
    path.write_bytes(gzip.compress(data))
    return path


def _parquet(tmp_path: Path, table: pa.Table, name: str = "f.parquet", **kwargs: object) -> Path:
    path = tmp_path / name
    pq.write_table(table, path, **kwargs)  # type: ignore[arg-type]
    return path


def _error(exc: pytest.ExceptionInfo[UploadContentError]) -> str:
    return exc.value.detail.render("es") if exc.value.detail else ""


# --- tipo ---------------------------------------------------------------------------------------------------------


def test_kind_for_recognizes_the_new_extensions() -> None:
    assert kind_for("Datos.CSV.GZ") == "csv.gz" and kind_for("datos.parquet") == "parquet"
    for bad in ("x.gz", "x.tar.gz", "x.csv.bz2", "x.pq"):  # solo .csv.gz: un .gz cualquiera no dice qué contiene
        with pytest.raises(UploadTypeError):
            kind_for(bad)
    assert parse_kind("csv.gz") == "csv.gz" and parse_kind("parquet") == "parquet"
    with pytest.raises(ValueError):
        parse_kind("gz")


# --- .csv.gz ------------------------------------------------------------------------------------------------------


def test_gzip_csv_is_accepted_and_read_like_a_csv(tmp_path: Path) -> None:
    text = "id;nombre\n" + "".join(f"{i};Begoña {i}\n" for i in range(5))
    path = _gz(tmp_path, text.encode("cp1252"))

    check_content(path, "csv.gz", max_uncompressed=MB)
    info = describe(path, "csv.gz", ReadOptions())
    chunks = list(iter_frames(path, "csv.gz", ReadOptions(), max_rows=10, chunk_rows=2))

    assert info["delimiter"] == ";" and info["encoding"] == "cp1252" and info["columns"] == ["id", "nombre"]
    assert [len(c) for c in chunks] == [2, 2, 1] and chunks[2]["nombre"].iloc[0] == "Begoña 4"
    assert list(chunks[1].index) == [2, 3]  # índice seguido, como un CSV


def test_gzip_with_several_members_is_read_entirely(tmp_path: Path) -> None:
    path = tmp_path / "f.csv.gz"
    path.write_bytes(gzip.compress(b"id\n1\n") + gzip.compress(b"2\n3\n"))

    check_content(path, "csv.gz", max_uncompressed=MB)

    assert list(read_frame(path, "csv.gz", ReadOptions(), max_rows=10)["id"]) == ["1", "2", "3"]


def test_gzip_bomb_is_cut_at_the_uncompressed_limit(tmp_path: Path) -> None:
    path = _gz(tmp_path, b"a\n" + b"0" * (3 * MB))  # unos 3 KB comprimido

    assert path.stat().st_size < 64 * 1024
    with pytest.raises(UploadContentError) as exc:
        check_content(path, "csv.gz", max_uncompressed=MB)
    assert "pasa de 1 MB" in _error(exc)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"id\n1\n", "no está comprimido con gzip"),  # extensión .csv.gz sin gzip
        (gzip.compress(b"id\n" + b"1\n" * 10_000)[:-20], "dañado o incompleto"),  # truncado
        (gzip.compress(b"id\n1\n")[:10] + b"\xff" * 30, "dañado o incompleto"),  # datos corruptos
        (gzip.compress(b"a,b\n\x00\x01"), "bytes nulos"),
    ],
)
def test_invalid_gzip_is_rejected(tmp_path: Path, data: bytes, message: str) -> None:
    path = tmp_path / "f.csv.gz"
    path.write_bytes(data)

    with pytest.raises(UploadContentError) as exc:
        check_content(path, "csv.gz", max_uncompressed=MB)
    assert message in _error(exc)


def test_gzip_row_limit_is_checked_when_reading(tmp_path: Path) -> None:
    path = _gz(tmp_path, b"id\n" + b"".join(f"{i}\n".encode() for i in range(11)))

    with pytest.raises(UploadContentError) as exc:
        list(iter_frames(path, "csv.gz", ReadOptions(), max_rows=10, chunk_rows=4))
    assert "más de 10 filas" in _error(exc)


# --- Parquet ------------------------------------------------------------------------------------------------------


def _typed() -> pa.Table:
    return pa.table(
        {
            "id": pa.array([1, 2, None], pa.int64()),
            "nombre": ["ana", None, "eva"],
            "alta": pa.array([dt.date(2026, 1, 2), None, dt.date(2026, 12, 21)], pa.date32()),
            "hora": pa.array([dt.datetime(2026, 1, 2, 3, 4, 5), None, None], pa.timestamp("us")),
            "importe": pa.array([Decimal("1.50"), None, Decimal("-2.25")], pa.decimal128(10, 2)),
            "activo": [True, False, None],
        }
    )


def test_parquet_is_accepted_and_keeps_its_types(tmp_path: Path) -> None:
    path = _parquet(tmp_path, _typed())

    check_content(path, "parquet", max_uncompressed=MB, max_rows=10)
    frame = read_frame(path, "parquet", ReadOptions(), max_rows=10)
    info = describe(path, "parquet", ReadOptions())

    assert list(frame.columns) == ["id", "nombre", "alta", "hora", "importe", "activo"]
    assert frame["importe"].iloc[0] == Decimal("1.50") and frame["alta"].iloc[2] == dt.date(2026, 12, 21)
    assert str(frame["hora"].dtype).startswith("datetime64") and frame["id"].isna().iloc[2]
    assert info["columns"] == list(frame.columns) and len(info["sample"]) == 3
    assert "delimiter" not in info and "encoding" not in info and "sheets" not in info


def test_parquet_is_read_in_chunks_with_a_continuous_index(tmp_path: Path) -> None:
    path = _parquet(tmp_path, pa.table({"id": list(range(7))}), row_group_size=3)

    chunks = list(iter_frames(path, "parquet", ReadOptions(), max_rows=10, chunk_rows=2))

    assert sum(len(c) for c in chunks) == 7 and list(chunks[-1].index)[-1] == 6
    assert [int(v) for c in chunks for v in c["id"]] == list(range(7))


def test_empty_parquet_gives_one_empty_chunk_with_its_columns(tmp_path: Path) -> None:
    path = _parquet(tmp_path, pa.table({"id": pa.array([], pa.int64()), "n": pa.array([], pa.string())}))

    chunks = list(iter_frames(path, "parquet", ReadOptions(), max_rows=10))

    assert len(chunks) == 1 and list(chunks[0].columns) == ["id", "n"] and chunks[0].empty


def test_parquet_limits_rows_and_the_decoded_size(tmp_path: Path) -> None:
    """Un texto repetido va en diccionario: el pie dice unos KB sin comprimir, pero leído son 2 MB."""
    path = _parquet(tmp_path, pa.table({"t": ["x" * 1000] * 2000}), compression="zstd")
    metadata = pq.ParquetFile(path).metadata
    encoded = sum(metadata.row_group(i).total_byte_size for i in range(metadata.num_row_groups))

    assert path.stat().st_size < 64 * 1024 and encoded < MB  # el pie solo no lo frenaría
    with pytest.raises(UploadContentError) as too_big:
        check_content(path, "parquet", max_uncompressed=MB, max_rows=10_000)
    with pytest.raises(UploadContentError) as too_many:
        check_content(path, "parquet", max_uncompressed=10 * MB, max_rows=1999)
    with pytest.raises(UploadContentError):
        list(iter_frames(path, "parquet", ReadOptions(), max_rows=1999))
    assert "pasa de 1 MB" in _error(too_big) and "más de 1999 filas" in _error(too_many)


def test_parquet_over_the_limit_in_its_footer_is_rejected_without_reading_it(tmp_path: Path) -> None:
    path = _parquet(tmp_path, pa.table({"n": pa.array(range(300_000), pa.int64())}), compression="zstd")

    with pytest.raises(UploadContentError) as exc:
        check_content(path, "parquet", max_uncompressed=MB)
    assert "pasa de 1 MB" in _error(exc)


def test_nested_parquet_columns_are_rejected(tmp_path: Path) -> None:
    table = pa.table({"id": [1], "tags": pa.array([["a", "b"]]), "s": pa.array([{"x": 1}])})
    path = _parquet(tmp_path, table)

    with pytest.raises(UploadContentError) as exc:
        check_content(path, "parquet", max_uncompressed=MB)
    assert "anidadas" in _error(exc) and "tags, s" in _error(exc)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"id\n1\n", "no es un fichero Parquet"),
        (b"PAR1", "no es un fichero Parquet"),
        (b"PAR1" + b"\x00" * 40 + b"PAR1", "No se pudo abrir"),  # pie corrupto
    ],
)
def test_invalid_parquet_is_rejected(tmp_path: Path, data: bytes, message: str) -> None:
    path = tmp_path / "f.parquet"
    path.write_bytes(data)

    with pytest.raises(UploadContentError) as exc:
        check_content(path, "parquet", max_uncompressed=MB)
    assert message in _error(exc)
