"""Lectura segura de los ficheros de la carga bulk (CSV, CSV comprimido con gzip, Excel y Parquet), sin util_bbdd.

El fichero viene del usuario: se comprueba que el contenido corresponde a la extensión (texto sin NUL para CSV, gzip
para ``.csv.gz``, ZIP con ``xl/workbook.xml`` para ``.xlsx``, ``PAR1`` para Parquet), se limita el tamaño descomprimido
de ``.xlsx``, ``.csv.gz`` y Parquet (``upload_max_uncompressed_mb``: bombas de descompresión) y el número de filas. Las
macros (``.xlsm``) y las columnas anidadas de Parquet no se admiten.

Un CSV nunca se carga entero en memoria: la codificación se comprueba decodificándolo por bloques y ``iter_frames`` lo
lee en bloques de ``CHUNK_ROWS`` filas (vista previa y carga de ficheros grandes). Un ``.csv.gz`` se guarda comprimido
y se descomprime por bloques en cada lectura (W-11: +0,5 s por pasada de 1 M de filas); su tamaño descomprimido se
mide entero en la subida. Un Parquet también se lee por bloques (``iter_batches``); sus filas vienen en el pie, y su
tamaño descomprimido se acota con las cabeceras de página antes de leer nada (``parquet_pages``) y después con lo que
ocupan las columnas leídas. Un Excel se lee entero (su tamaño lo acota ``upload_max_uncompressed_mb``) con calamine
(``XLSX_ENGINE``) y se abre una sola vez por lectura.
"""

from __future__ import annotations

import codecs
import csv
import gzip
import io
import re
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any, Final, Literal

from app.domain.uploads.errors import NoColumnsError, UploadContentError, UploadTypeError
from app.domain.uploads.parquet_pages import PageHeaderError, declared_uncompressed
from app.i18n import Msg

Kind = Literal["csv", "xlsx", "csv.gz", "parquet"]

#: Extensión → tipo (``Upload.kind``, como mucho 8 caracteres; el fichero se guarda como ``<id>.<tipo>``).
KINDS: Final[dict[str, Kind]] = {".csv": "csv", ".xlsx": "xlsx", ".csv.gz": "csv.gz", ".parquet": "parquet"}
#: Tipos de texto delimitado: separador y codificación detectados o elegidos.
CSV_KINDS: Final[frozenset[Kind]] = frozenset({"csv", "csv.gz"})


def parse_kind(value: str) -> Kind:
    """``value`` como :data:`Kind`; un tipo desconocido es un error de programación (lo valida la subida)."""
    for kind in KINDS.values():
        if value == kind:
            return kind
    raise ValueError(f"Tipo de fichero no soportado: {value!r}")


ENCODINGS: Final = ("utf-8", "cp1252", "latin-1")
DELIMITERS: Final = (",", ";", "\t", "|")
#: Filas de cada bloque al leer un CSV por partes (vista previa y carga).
CHUNK_ROWS: Final = 50_000
#: Lector de ``.xlsx`` de pandas (``python-calamine``, Rust). Medido el 2026-12-15 (M1, sesión
#: 2026-12-15-rendimiento-excel-recuentos): openpyxl lee entera la tabla de cadenas común del libro en cada apertura
#: (14 s con 3 M de cadenas; calamine, 1 s) y los DataFrame salen idénticos. calamine no expande entidades XML: un libro
#: con un DOCTYPE que las define (Excel no los escribe) no se puede leer.
XLSX_ENGINE: Final = "calamine"
_SNIFF_BYTES: Final = 64 * 1024
_DECODE_BLOCK: Final = 1024 * 1024
_MB: Final = 1024 * 1024
_GZIP_MAGIC: Final = b"\x1f\x8b"
_PARQUET_MAGIC: Final = b"PAR1"
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def display_name(filename: str | None) -> str:
    """Nombre que se muestra: solo la última parte, sin caracteres de control y acotado (nunca es una ruta)."""
    name = PurePath((filename or "").replace("\\", "/")).name
    return _CONTROL.sub("", name).strip()[:255] or "fichero"


def kind_for(filename: str | None) -> Kind:
    """Tipo por la extensión (``.csv.gz`` es la única doble).

    Raises:
        UploadTypeError: No es ``.csv``, ``.csv.gz``, ``.xlsx`` ni ``.parquet``.
    """
    name = display_name(filename).lower()
    kind = KINDS.get(".csv.gz" if name.endswith(".csv.gz") else PurePath(name).suffix)
    if kind is None:
        raise UploadTypeError()
    return kind


def check_content(path: Path, kind: Kind, *, max_uncompressed: int, max_rows: int | None = None) -> None:
    """Comprueba que el contenido es del tipo declarado.

    Args:
        max_uncompressed: Bytes descomprimidos como máximo de un ``.xlsx``, ``.csv.gz`` o Parquet.
        max_rows: Filas como máximo de un Parquet (vienen en su pie); los demás tipos se cuentan al leerlos.

    Raises:
        UploadContentError: Binario disfrazado de CSV; gzip no válido, dañado o que descomprimido supera
            ``max_uncompressed`` bytes; ZIP que no es un libro de Excel, con macros o demasiado grande descomprimido;
            Parquet no válido, con columnas anidadas, demasiado grande descomprimido o con más de ``max_rows`` filas.
    """
    if kind == "csv":
        with path.open("rb") as handle:
            head = handle.read(_SNIFF_BYTES)
        if b"\x00" in head:
            raise UploadContentError(Msg("uploads.csv_null_bytes"))
        return
    if kind == "csv.gz":
        _check_gzip(path, max_uncompressed)
        return
    if kind == "parquet":
        _check_parquet(path, max_uncompressed, max_rows)
        return
    if not zipfile.is_zipfile(path):
        raise UploadContentError(Msg("uploads.xlsx_not_zip"))
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "xl/workbook.xml" not in names:
            raise UploadContentError(Msg("uploads.xlsx_not_workbook"))
        if any(name.lower().endswith("vbaproject.bin") for name in names):
            raise UploadContentError(Msg("uploads.xlsx_macros"))
        if sum(info.file_size for info in archive.infolist()) > max_uncompressed:
            raise UploadContentError(Msg("uploads.xlsx_uncompressed_too_large"))


def _check_gzip(path: Path, max_uncompressed: int) -> None:
    """gzip válido, sin NUL al principio y que descomprimido no pasa de ``max_uncompressed`` bytes.

    Se descomprime entero por bloques sin escribir nada: ``GzipFile.read(n)`` nunca devuelve más de ``n`` bytes, así
    que una bomba se corta en cuanto pasa el tope.
    """
    with path.open("rb") as handle:
        if handle.read(len(_GZIP_MAGIC)) != _GZIP_MAGIC:
            raise UploadContentError(Msg("uploads.gz_not_gzip"))
    head = b""
    total = 0
    try:
        with gzip.open(path, "rb") as handle:
            while block := handle.read(_DECODE_BLOCK):
                if len(head) < _SNIFF_BYTES:
                    head += block[: _SNIFF_BYTES - len(head)]
                total += len(block)
                if total > max_uncompressed:
                    raise UploadContentError(Msg("uploads.gz_uncompressed_too_large", max_mb=max_uncompressed // _MB))
    except OSError, EOFError, zlib.error:  # BadGzipFile es un OSError; EOFError: fichero truncado
        raise UploadContentError(Msg("uploads.gz_corrupt")) from None
    if b"\x00" in head:
        raise UploadContentError(Msg("uploads.csv_null_bytes"))


def _check_parquet(path: Path, max_uncompressed: int, max_rows: int | None) -> None:
    """``PAR1`` al principio y al final, pie legible, sin columnas anidadas y dentro de los topes.

    El pie (``FileMetaData``, con los límites de Thrift de pyarrow) da las filas y el tamaño de los grupos de filas sin
    comprimir (``total_byte_size``), pero lo escribe quien hace el fichero y pyarrow no lo contrasta con las páginas:
    es solo un filtro rápido. Antes de descomprimir nada se suma el tamaño que declara cada cabecera de página, que
    pyarrow sí hace cumplir (``parquet_pages``: una página ZSTD de 20 KB con 600 MB de ceros y un pie de 24 bytes
    llevaba la validación a 1,9 GB, S-1 de ``2026-12-22-security-parquet-paginas``). Ese tamaño es el de los datos
    **codificados**: una columna de texto con diccionario guarda cada valor una vez, y al leerla se repite en cada fila
    (60 KB en disco, 2 MB leídos). Por eso, si cabe, se recorre el fichero con los textos como diccionario (sin
    expandirlos) y se suma lo que ocuparían leídos (``_parquet_decoded_bytes``).
    """
    with path.open("rb") as handle:
        head = handle.read(len(_PARQUET_MAGIC))
        size = handle.seek(0, 2)
        handle.seek(max(0, size - len(_PARQUET_MAGIC)))
        tail = handle.read(len(_PARQUET_MAGIC))
    if size < 3 * len(_PARQUET_MAGIC) or head != _PARQUET_MAGIC or tail != _PARQUET_MAGIC:
        raise UploadContentError(Msg("uploads.parquet_not_parquet"))
    import pyarrow as pa

    with _parquet(path) as book:
        metadata = book.metadata
        schema = book.schema_arrow
    nested = [field.name for field in schema if pa.types.is_nested(field.type)]
    if nested:
        raise UploadContentError(Msg("uploads.parquet_nested", columns=", ".join(nested[:5])))
    uncompressed = sum(metadata.row_group(i).total_byte_size for i in range(metadata.num_row_groups))
    if uncompressed > max_uncompressed:
        raise UploadContentError(Msg("uploads.parquet_uncompressed_too_large", max_mb=max_uncompressed // _MB))
    if max_rows is not None and metadata.num_rows > max_rows:
        raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
    try:
        with path.open("rb") as handle:
            declared = declared_uncompressed(handle, size, metadata, max_uncompressed)
    except PageHeaderError:
        raise UploadContentError(Msg("uploads.parquet_unreadable")) from None
    if declared > max_uncompressed:
        raise UploadContentError(Msg("uploads.parquet_uncompressed_too_large", max_mb=max_uncompressed // _MB))
    with _reading():
        decoded = _parquet_decoded_bytes(path, schema, max_uncompressed)
    if decoded > max_uncompressed:
        raise UploadContentError(Msg("uploads.parquet_uncompressed_too_large", max_mb=max_uncompressed // _MB))


def _parquet_decoded_bytes(path: Path, schema: Any, limit: int) -> int:
    """Bytes que ocupan las columnas leídas, sin expandir los diccionarios; para en cuanto pasa de ``limit``.

    Los textos y binarios se leen como diccionario (``read_dictionary``): su tamaño leído es la suma de las longitudes
    de los valores que indica cada fila (``take`` sobre las longitudes del diccionario), sin crear las cadenas. El
    resto de columnas, por su tamaño en memoria.
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    texts = [
        field.name for field in schema
        if pa.types.is_string(field.type) or pa.types.is_large_string(field.type)
        or pa.types.is_binary(field.type) or pa.types.is_large_binary(field.type)
    ]  # fmt: skip
    total = 0
    with pq.ParquetFile(path, read_dictionary=texts) as book:
        for batch in book.iter_batches(batch_size=CHUNK_ROWS):
            for column in batch.columns:
                if pa.types.is_dictionary(column.type):
                    lengths = pc.binary_length(column.dictionary)
                    total += int(pc.sum(pc.take(lengths, column.indices)).as_py() or 0)
                else:
                    total += column.nbytes
            if total > limit:
                return total
    return total


@dataclass(frozen=True)
class ReadOptions:
    """Cómo leer el fichero: hoja de Excel o separador y codificación del CSV (``None`` = automático)."""

    sheet: str | None = None
    delimiter: str | None = None
    encoding: str | None = None


def _codec(encoding: str) -> str:
    return "utf-8-sig" if encoding == "utf-8" else encoding  # sin el BOM en la primera columna


def _open_bytes(path: Path, kind: Kind) -> gzip.GzipFile | io.BufferedReader:
    """El contenido del CSV en bytes: descomprimido por bloques si es un ``.csv.gz``."""
    return gzip.open(path, "rb") if kind == "csv.gz" else path.open("rb")


def _decodes(path: Path, kind: Kind, encoding: str) -> bool:
    """Si el fichero entero se decodifica con ``encoding`` (por bloques, sin cargarlo en memoria)."""
    try:
        decoder = codecs.getincrementaldecoder(_codec(encoding))()
        with _open_bytes(path, kind) as handle:
            while block := handle.read(_DECODE_BLOCK):
                decoder.decode(block)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError, LookupError:
        return False
    return True


def _csv_format(path: Path, kind: Kind, options: ReadOptions) -> tuple[str, str]:
    """Codificación (la indicada o la primera de ``ENCODINGS`` que funcione) y separador (el indicado o detectado)."""
    candidates = (options.encoding,) if options.encoding else ENCODINGS
    encoding = next((c for c in candidates if _decodes(path, kind, c)), None)
    if encoding is None:
        raise UploadContentError(
            Msg("uploads.csv_encoding", encoding=options.encoding)
            if options.encoding
            else Msg("uploads.csv_encoding_default")
        )
    if options.delimiter:
        return encoding, options.delimiter
    with io.TextIOWrapper(_open_bytes(path, kind), encoding=_codec(encoding), newline="") as handle:
        head = handle.read(_SNIFF_BYTES)
    try:
        return encoding, csv.Sniffer().sniff(head, delimiters="".join(DELIMITERS)).delimiter
    except csv.Error:
        return encoding, ","


@contextmanager
def _reading() -> Iterator[None]:
    """Errores de pandas/openpyxl como ``UploadContentError``: solo el tipo, nunca el contenido."""
    try:
        yield
    except UploadContentError:
        raise
    except Exception as exc:
        raise UploadContentError(Msg("uploads.unreadable", exc_type=type(exc).__name__)) from None


def _read_csv(path: Path, kind: Kind, csv_format: tuple[str, str], **kwargs: Any) -> Any:
    import pandas as pd

    encoding, delimiter = csv_format
    compression = "gzip" if kind == "csv.gz" else None
    return pd.read_csv(path, sep=delimiter, encoding=_codec(encoding), compression=compression, **kwargs)


def _columns(frame: Any) -> Any:
    """``frame`` con los nombres de columna limpios; sin columnas (p. ej. una hoja vacía), ``NoColumnsError``."""
    if len(frame.columns) == 0:
        raise NoColumnsError(Msg("uploads.no_columns"))
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame


@contextmanager
def _workbook(path: Path) -> Iterator[Any]:
    """``pd.ExcelFile`` del libro: **una** apertura para las hojas y los datos.

    Abrir el libro es lo caro: se lee entera la tabla de cadenas común (``xl/sharedStrings.xml``), también la de hojas
    que no se leen (medido el 2026-12-15 con 3 M de cadenas distintas: 15 s con openpyxl, 1 s con calamine). Antes se
    abría 2 o 3 veces.

    Raises:
        UploadContentError: El libro no se puede abrir.
    """
    import pandas as pd

    try:
        book = pd.ExcelFile(path, engine=XLSX_ENGINE)
    except Exception:
        raise UploadContentError(Msg("uploads.workbook_unreadable")) from None
    with book:
        yield book


@contextmanager
def _parquet(path: Path) -> Iterator[Any]:
    """``pyarrow.parquet.ParquetFile`` abierto (solo lee el pie al abrir).

    Raises:
        UploadContentError: El pie no se puede leer.
    """
    import pyarrow.parquet as pq

    try:
        book = pq.ParquetFile(path)
    except Exception:
        raise UploadContentError(Msg("uploads.parquet_unreadable")) from None
    with book:
        yield book


def _parquet_batches(book: Any, chunk_rows: int) -> Iterator[Any]:
    """``DataFrame`` de cada bloque de ``chunk_rows`` filas, con el índice seguido (como los bloques de un CSV)."""
    import pandas as pd

    start = 0
    for batch in book.iter_batches(batch_size=chunk_rows):
        frame = batch.to_pandas()
        frame.index = pd.RangeIndex(start, start + len(frame))
        start += len(frame)
        yield frame


def _read_parquet(path: Path, limit: int) -> Any:
    """Las primeras ``limit`` filas de un Parquet (todas las columnas)."""
    import pandas as pd

    with _parquet(path) as book:
        frames: list[Any] = []
        rows = 0
        for frame in _parquet_batches(book, min(limit, CHUNK_ROWS) or 1):
            frames.append(frame)
            rows += len(frame)
            if rows >= limit:
                break
        if not frames:
            return book.schema_arrow.empty_table().to_pandas()
        return pd.concat(frames).iloc[:limit]


def sheet_names(path: Path) -> list[str]:
    """Hojas de un ``.xlsx``."""
    with _workbook(path) as book:
        return [str(name) for name in book.sheet_names]


def _read_xlsx(path: Path, options: ReadOptions, limit: int) -> tuple[Any, list[str]]:
    """Hoja pedida (o la primera), hasta ``limit`` filas, y las hojas del libro, de la misma apertura."""
    import pandas as pd

    with _workbook(path) as book:
        sheets = [str(name) for name in book.sheet_names]
        sheet = options.sheet or sheets[0]
        if sheet not in sheets:
            raise UploadContentError(Msg("uploads.missing_sheet", sheet=sheet))
        # ``read_excel`` con un ``ExcelFile`` reutiliza su apertura (``ExcelFile.parse`` está obsoleto en pandas 3.1).
        return pd.read_excel(book, sheet_name=sheet, nrows=limit), sheets


def _load(path: Path, kind: Kind, options: ReadOptions, limit: int) -> tuple[Any, list[str] | None]:
    """``DataFrame`` sin comprobar sus columnas y, en un Excel, las hojas del libro (``None`` en un CSV)."""
    with _reading():
        if kind in CSV_KINDS:
            return _read_csv(path, kind, _csv_format(path, kind, options), nrows=limit), None
        if kind == "parquet":
            return _read_parquet(path, limit), None
        return _read_xlsx(path, options, limit)


def read_frame(path: Path, kind: Kind, options: ReadOptions, *, max_rows: int, nrows: int | None = None) -> Any:
    """``DataFrame`` del fichero (todas las columnas como las infiere pandas; celdas vacías → ``NaN``/``NULL``).

    Args:
        nrows: Leer solo las primeras filas (vista de columnas); ``None`` = todo, con el límite ``max_rows``.

    Raises:
        UploadContentError: No se puede leer, la hoja no existe, no tiene columnas o supera ``max_rows``.
    """
    frame, _ = _load(path, kind, options, nrows if nrows is not None else max_rows + 1)
    frame = _columns(frame)
    if nrows is None and len(frame) > max_rows:
        raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
    return frame


def iter_frames(
    path: Path, kind: Kind, options: ReadOptions, *, max_rows: int, chunk_rows: int = CHUNK_ROWS
) -> Iterator[Any]:
    """Bloques ``DataFrame`` del fichero, con las mismas columnas; siempre al menos uno (vacío si no hay filas).

    Un CSV (también ``.csv.gz``) o un Parquet se leen por bloques de ``chunk_rows`` filas sin cargarlos enteros; un
    Excel da un solo bloque (``read_frame``). Cada llamada vuelve a abrir el fichero: sirve para recorrerlo varias veces
    (contar, cargar).

    Raises:
        UploadContentError: Como ``read_frame``; las filas de más se detectan al llegar a ellas.
    """
    if kind == "parquet":
        yield from _iter_parquet(path, max_rows=max_rows, chunk_rows=chunk_rows)
        return
    if kind not in CSV_KINDS:
        yield read_frame(path, kind, options, max_rows=max_rows)
        return
    csv_format = _csv_format(path, kind, options)
    with _reading():
        header = _columns(_read_csv(path, kind, csv_format, nrows=0))
        reader = _read_csv(path, kind, csv_format, chunksize=chunk_rows)
    rows, chunks = 0, 0
    with reader:
        while True:
            with _reading():
                frame = next(reader, None)
            if frame is None:
                break
            rows, chunks = rows + len(frame), chunks + 1
            if rows > max_rows:
                raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
            yield _columns(frame)
    if not chunks:
        yield header


def _iter_parquet(path: Path, *, max_rows: int, chunk_rows: int) -> Iterator[Any]:
    """Bloques de un Parquet (``iter_frames``)."""
    with _parquet(path) as book:
        if book.metadata.num_rows > max_rows:
            raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
        batches = _parquet_batches(book, chunk_rows)
        chunks = 0
        while True:
            with _reading():
                frame = next(batches, None)
            if frame is None:
                break
            chunks += 1
            yield _columns(frame)
        if not chunks:
            with _reading():
                header = book.schema_arrow.empty_table().to_pandas()
            yield _columns(header)


def describe(path: Path, kind: Kind, options: ReadOptions) -> dict[str, Any]:
    """Hojas (Excel), separador y codificación detectados (CSV y ``.csv.gz``), columnas y primeras filas para el mapeo.

    Una hoja de Excel vacía no es un error aquí: columnas vacías y la lista de hojas, para poder elegir otra (también si
    la vacía es la primera). La vista previa y la carga la siguen rechazando (``read_frame``). Un Excel se abre una sola
    vez: hojas, columnas y muestra salen de la misma apertura.
    """
    frame, sheets = _load(path, kind, options, 5)
    try:
        frame = _columns(frame)
    except NoColumnsError:
        if sheets is None:
            raise
        return {"columns": [], "sample": [], "sheets": sheets}
    info: dict[str, Any] = {"columns": list(frame.columns), "sample": _records(frame)}
    if sheets is not None:
        info["sheets"] = sheets
    elif kind in CSV_KINDS:
        info["encoding"], info["delimiter"] = _csv_format(path, kind, options)
    return info


def _records(frame: Any) -> list[list[Any]]:
    """Filas JSON (``NaN`` → ``None``, el resto como texto acotado)."""
    rows: list[list[Any]] = []
    for row in frame.itertuples(index=False):
        rows.append([None if _is_nan(v) else str(v)[:200] for v in row])
    return rows


def _is_nan(value: Any) -> bool:
    try:
        return bool(value != value)  # NaN es distinto de sí mismo
    except TypeError, ValueError:
        return False
