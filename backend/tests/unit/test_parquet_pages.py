"""Tamaño que declaran las páginas de un Parquet (S-1 de ``2026-12-22-security-parquet-paginas``).

Los dos ficheros de ``tests/fixtures/uploads`` salen de la prueba de concepto de esa revisión
(``scripts/gen_parquet_malo.py``): ``h1_bomba_zstd_50mb`` es una fila con un binario de 50 MB de ceros en una página
ZSTD (2 KB en disco) cuyo pie declara 24 bytes; ``h6_declara_menos`` es la misma página declarando 1000 bytes.

Los de ``h7`` a ``h9`` salen del AUDIT_CODE de ese commit (``.ai/sessions/2026-12-22-correcciones-auditoria``), con el
mismo generador: ``h7_campo_repetido_i64`` es ``h1`` con un segundo campo 2 de tipo ``i64`` que dice 10 bytes (S-5);
``h8_relleno_parquet_mr`` esconde una página de 1 MB en los 100 bytes de relleno que pyarrow lee tras el fragmento
con un ``created_by`` de parquet-mr 1.2.8 (S-7); ``h9_num_rows_falso`` tiene 1 000 filas y un pie que dice 1 (S-11).
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.domain.uploads import files
from app.domain.uploads.errors import UploadContentError
from app.domain.uploads.files import check_content
from app.domain.uploads.parquet_pages import PageHeaderError, declared_uncompressed, pads_chunks, read_page_header

MB = 1024 * 1024
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "uploads"
BOMB = FIXTURES / "h1_bomba_zstd_50mb.parquet"
UNDERSTATED = FIXTURES / "h6_declara_menos.parquet"
DUPLICATED_SIZE = FIXTURES / "h7_campo_repetido_i64.parquet"
PADDED = FIXTURES / "h8_relleno_parquet_mr.parquet"
FALSE_NUM_ROWS = FIXTURES / "h9_num_rows_falso.parquet"


def _table(rows: int) -> pa.Table:
    return pa.table({
        "id": pa.array(range(rows), pa.int64()),
        "nombre": pa.array([None if i % 7 == 0 else f"nombre {i % 50}" for i in range(rows)]),
        "texto": pa.array([f"texto {i}" for i in range(rows)]),
        "importe": pa.array([i / 3 for i in range(rows)]),
    })  # fmt: skip


def _declared(path: Path, limit: int = 10**12, **kwargs: Any) -> int:
    metadata = pq.ParquetFile(path).metadata
    with path.open("rb") as handle:
        return declared_uncompressed(handle, path.stat().st_size, metadata, limit, **kwargs)


def _footer_uncompressed(path: Path) -> int:
    metadata = pq.ParquetFile(path).metadata
    return sum(
        metadata.row_group(g).column(c).total_uncompressed_size
        for g in range(metadata.num_row_groups)
        for c in range(metadata.num_columns)
    )


@pytest.mark.parametrize("compression", ["snappy", "zstd", "gzip", "none"])
@pytest.mark.parametrize("dictionary", [True, False])
@pytest.mark.parametrize("page_version", ["1.0", "2.0"])
def test_legit_files_declare_their_pages_and_are_accepted(
    tmp_path: Path, compression: str, dictionary: bool, page_version: str
) -> None:
    """Varios grupos de filas y páginas pequeñas (muchas por columna): la suma de las páginas no pasa del pie (que
    cuenta también las cabeceras) y el fichero se acepta."""
    path = tmp_path / "f.parquet"
    pq.write_table(
        _table(30_000), path, compression=compression, use_dictionary=dictionary, data_page_version=page_version,
        row_group_size=10_000, data_page_size=8 * 1024,
    )  # fmt: skip

    declared = _declared(path)

    assert 0 < declared <= _footer_uncompressed(path)
    check_content(path, "parquet", max_uncompressed=100 * MB, max_rows=100_000)


def test_parquet_without_rows_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "f.parquet"
    pq.write_table(pa.table({"id": pa.array([], pa.int64())}), path)

    assert _declared(path) <= _footer_uncompressed(path)
    check_content(path, "parquet", max_uncompressed=MB, max_rows=10)


def test_the_sum_stops_as_soon_as_it_passes_the_limit(tmp_path: Path) -> None:
    path = tmp_path / "f.parquet"
    pq.write_table(_table(30_000), path, data_page_size=8 * 1024)

    assert 1000 < _declared(path, limit=1000) < _declared(path)


def test_too_many_pages_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "f.parquet"
    pq.write_table(_table(30_000), path, data_page_size=1024)

    with pytest.raises(PageHeaderError, match="demasiadas páginas"):
        _declared(path, max_pages=10)


def test_the_bomb_declares_its_real_size() -> None:
    assert BOMB.stat().st_size < 4096
    assert _declared(BOMB) == 50 * MB + 4  # longitud del valor (4 bytes) y los 50 MB


def test_the_bomb_is_rejected_before_decompressing_anything(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_reading(*_args: object) -> int:
        raise AssertionError("no debe descomprimir")

    monkeypatch.setattr(files, "_parquet_decoded_bytes", no_reading)

    with pytest.raises(UploadContentError) as exc:
        check_content(BOMB, "parquet", max_uncompressed=10 * MB, max_rows=1000)
    assert exc.value.detail is not None and exc.value.detail.key == "uploads.parquet_uncompressed_too_large"


def test_a_page_that_understates_its_size_is_unreadable() -> None:
    """La cabecera dice 1000 bytes: pasa la suma, y pyarrow la rechaza al ver que descomprime más (sin reservarlo)."""
    with pytest.raises(UploadContentError) as exc:
        check_content(UNDERSTATED, "parquet", max_uncompressed=10 * MB, max_rows=1000)
    assert exc.value.detail is not None and exc.value.detail.key == "uploads.unreadable"


@pytest.mark.parametrize(
    "data",
    [
        b"",  # nada
        b"\x15",  # campo sin valor
        b"\xff\xff\xff",  # tipo desconocido
        b"\x15\x00\x15\x02\x00",  # sin tamaño comprimido
        b"\x15\x00\x15\x01\x15\x04\x00",  # tamaño descomprimido negativo
        b"\x19\xf8" + b"\x80" * 20,  # lista enorme truncada
    ],
)
def test_malformed_headers_are_rejected(data: bytes) -> None:
    with pytest.raises(PageHeaderError):
        read_page_header(data)


def test_a_valid_header_gives_its_sizes() -> None:
    # tipo 0 (DATA_PAGE), 100 descomprimido, 40 comprimido, data_page_header {num_values: 3}
    header = bytes([0x15, 0x00, 0x15, 0xC8, 0x01, 0x15, 0x50, 0x2C, 0x15, 0x06, 0x00, 0x00])

    assert read_page_header(header + b"resto") == (100, 40, len(header))


class _Column:
    def __init__(self, data_offset: int, size: int) -> None:
        self.data_page_offset = data_offset
        self.dictionary_page_offset = None
        self.has_dictionary_page = False
        self.total_compressed_size = size
        self.num_values = 1


class _Metadata:
    num_row_groups = 1

    def __init__(self, column: _Column) -> None:
        self._column = column

    def row_group(self, _index: int) -> Any:
        column = self._column
        return type("RowGroup", (), {"num_columns": 1, "column": lambda _self, _i: column})()


@pytest.mark.parametrize(("offset", "size"), [(2, 10), (4, 10_000), (4, -1)])
def test_chunks_outside_the_file_are_rejected(offset: int, size: int) -> None:
    with pytest.raises(PageHeaderError, match="fuera del fichero"):
        declared_uncompressed(io.BytesIO(b"x" * 100), 100, _Metadata(_Column(offset, size)), 10**9)


def test_a_page_that_overflows_its_chunk_is_rejected() -> None:
    header = bytes([0x15, 0x00, 0x15, 0xC8, 0x01, 0x15, 0x50, 0x2C, 0x15, 0x06, 0x00, 0x00])  # 40 bytes comprimidos
    data = b"PAR1" + header + b"x" * 10  # pero el fragmento solo tiene 10

    with pytest.raises(PageHeaderError, match="fuera de su fragmento"):
        declared_uncompressed(io.BytesIO(data), len(data), _Metadata(_Column(4, len(header) + 10)), 10**9)


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def test_a_header_larger_than_the_first_read_is_read_entirely() -> None:
    """Estadísticas grandes en la cabecera: la lectura se amplía (4 KB, 16 KB…) hasta que cabe."""
    big = 20_000
    # tipo 0, 100 descomprimido, 40 comprimido y un campo 9 binario de 20 000 bytes que se salta
    header = bytes([0x15, 0x00, 0x15, 0xC8, 0x01, 0x15, 0x50, 0x68]) + _varint(big) + b"s" * big + b"\x00"
    data = b"PAR1" + header + b"x" * 40

    declared = declared_uncompressed(io.BytesIO(data), len(data), _Metadata(_Column(4, len(header) + 40)), 10**9)

    assert declared == 100


# ─── AUDIT_CODE de aa64f83 (.ai/sessions/2026-12-22-correcciones-auditoria) ──────────────────────────────────────────


@pytest.fixture
def no_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    """Falla si la validación llega a leer las columnas: los rechazos de abajo tienen que ser antes."""

    def fail(*_args: object) -> int:
        raise AssertionError("no debe leer el fichero")

    monkeypatch.setattr(files, "_parquet_decoded_bytes", fail)


def _rejected_with(path: Path, key: str, *, max_mb: int = 10, max_rows: int = 1_000_000) -> None:
    with pytest.raises(UploadContentError) as exc:
        check_content(path, "parquet", max_uncompressed=max_mb * MB, max_rows=max_rows)
    assert exc.value.detail is not None and exc.value.detail.key == key


_VALID = bytes([0x15, 0x00, 0x15, 0xC8, 0x01, 0x15, 0x50, 0x2C, 0x15, 0x06, 0x00])  # sin el STOP final


@pytest.mark.parametrize(
    "data",
    [
        _VALID + bytes([0x06, 0x04, 0x14, 0x00]),  # campo 2 otra vez, como i64 (10): Thrift C++ lo saltaría
        _VALID + bytes([0x05, 0x04, 0x14, 0x00]),  # campo 2 otra vez, como i32
        _VALID + bytes([0x05, 0x06, 0x02, 0x00]),  # campo 3 otra vez
        bytes([0x15, 0x00, 0x16, 0xC8, 0x01, 0x15, 0x50, 0x00]),  # campo 2 solo como i64
        bytes([0x14, 0x00, 0x15, 0xC8, 0x01, 0x15, 0x50, 0x00]),  # campo 1 como i16
    ],
)
def test_size_fields_must_be_single_i32(data: bytes) -> None:
    """S-5: el lector tiene que leer lo mismo que Thrift C++, que solo asigna el campo si llega como ``i32``."""
    with pytest.raises(PageHeaderError, match="repetido o con otro tipo"):
        read_page_header(data)


@pytest.mark.usefixtures("no_reading")
def test_a_duplicated_size_field_is_unreadable() -> None:
    """S-5: ``h1`` con un segundo campo 2 que dice 10 bytes; pyarrow descomprimiría los 50 MB."""
    assert DUPLICATED_SIZE.stat().st_size < 4096
    _rejected_with(DUPLICATED_SIZE, "uploads.parquet_unreadable")


@pytest.mark.parametrize(
    ("created_by", "pads"),
    [
        ("parquet-mr version 1.2.8 (build abc)", True),
        ("parquet-mr version 1.2", True),
        ("parquet-mr", True),
        ("  parquet-mr version 0.1", True),
        ("parquet-mr version abc version 1.3.0", True),  # pyarrow lee la versión tras la primera palabra
        ("Parquet-MR version 1.2.8", True),  # pyarrow no lo rellena; aquí se rechaza igual (más estricto)
        ("parquet-mr version 1.2.9", False),
        ("parquet-mr version 1.12.3 (build 123)", False),
        ("parquet-mr version 1.2.9-SNAPSHOT", False),
        ("parquet-cpp-arrow version 26.0.1", False),
        ("", False),
        (None, False),
    ],
)
def test_parquet_mr_before_1_2_9_pads_chunks(created_by: str | None, pads: bool) -> None:
    """S-7: los casos en los que pyarrow 26.0.1 lee el relleno se midieron con ``h8`` cambiando ``created_by``."""
    assert pads_chunks(created_by) is pads


@pytest.mark.usefixtures("no_reading")
def test_a_page_hidden_in_the_padding_is_unreadable() -> None:
    """S-7: la suma de las páginas da 5 bytes; pyarrow leería además 1 MB del relleno."""
    assert _declared(PADDED) < 100
    _rejected_with(PADDED, "uploads.parquet_unreadable")


@pytest.mark.usefixtures("no_reading")
def test_fixed_width_columns_are_bounded_before_reading(tmp_path: Path) -> None:
    """S-6: enteros a cero con diccionario/RLE declaran muy poco y se expanden a filas × columnas × 8 bytes al leer."""
    path = tmp_path / "f.parquet"
    rows, columns = 10_000, 100
    pq.write_table(pa.table({f"c{i}": pa.array([0] * rows, pa.int64()) for i in range(columns)}), path)
    assert path.stat().st_size < 200 * 1024 and _declared(path) < MB

    _rejected_with(path, "uploads.parquet_uncompressed_too_large", max_mb=5)  # leídas: unos 8 MB


def test_the_row_limit_uses_the_row_groups() -> None:
    """S-11: el pie del fichero dice 1 fila; el grupo, que es lo que lee pyarrow, 1 000."""
    metadata = pq.ParquetFile(FALSE_NUM_ROWS).metadata
    assert metadata.num_rows == 1 and metadata.row_group(0).num_rows == 1000

    _rejected_with(FALSE_NUM_ROWS, "uploads.too_many_rows", max_rows=100)


def test_the_upload_validates_parquet_in_a_subprocess(tmp_path: Path) -> None:
    """S-8: con ``isolated=True`` la validación corre en un hijo; el rechazo vuelve con su mensaje y parámetros."""
    with pytest.raises(UploadContentError) as exc:
        check_content(BOMB, "parquet", max_uncompressed=10 * MB, max_rows=1000, isolated=True)
    assert exc.value.detail is not None and exc.value.detail.key == "uploads.parquet_uncompressed_too_large"
    assert exc.value.detail.params == {"max_mb": 10}

    legit = tmp_path / "f.parquet"
    pq.write_table(_table(1000), legit)
    check_content(legit, "parquet", max_uncompressed=10 * MB, max_rows=1000, isolated=True)


def test_a_validation_child_that_dies_leaves_the_file_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    """S-8: si el núcleo mata al hijo (memoria) o no responde a tiempo, la API sigue y el fichero es ilegible."""
    from app.integrations.util_bbdd import isolated

    def died(*_args: object, **_kwargs: object) -> isolated.TaskResult:
        return isolated.TaskResult(None, isolated.TaskError("unknown", "ProcessDied"), 5)

    monkeypatch.setattr(isolated, "run_isolated", died)

    with pytest.raises(UploadContentError) as exc:
        check_content(BOMB, "parquet", max_uncompressed=10 * MB, max_rows=1000, isolated=True)
    assert exc.value.detail is not None and exc.value.detail.key == "uploads.parquet_unreadable"
