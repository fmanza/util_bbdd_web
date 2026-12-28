"""Lectura segura de los ficheros de la carga bulk (CSV, CSV comprimido con gzip, Excel y Parquet).

El CSV y el Excel se leen sin deducir tipos (``integrations/util_bbdd/tabular.py``): ``01234`` y ``NA`` llegan como están
en el fichero y los convierte la carga según la columna de la tabla.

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
import logging
import re
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any, Final, Literal

from app.domain.uploads.errors import NoColumnsError, UploadContentError, UploadTypeError
from app.domain.uploads.parquet_pages import PageHeaderError, declared_uncompressed, pads_chunks
from app.i18n import Msg
from app.integrations.util_bbdd import tabular

logger = logging.getLogger(__name__)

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
#: Nombre que da pyarrow a un índice de pandas sin nombre al escribirlo.
_UNNAMED_INDEX: Final = re.compile(r"__index_level_\d+__")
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


def check_content(
    path: Path, kind: Kind, *, max_uncompressed: int, max_rows: int | None = None, isolated: bool = False
) -> None:
    """Comprueba que el contenido es del tipo declarado.

    Args:
        max_uncompressed: Bytes descomprimidos como máximo de un ``.xlsx``, ``.csv.gz`` o Parquet.
        max_rows: Filas como máximo de un Parquet (vienen en su pie); los demás tipos se cuentan al leerlos.
        isolated: Validar el Parquet en un subproceso (:func:`_check_parquet_isolated`). Lo pide la subida, que corre
            en el proceso de la API.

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
        if isolated:
            _check_parquet_isolated(path, max_uncompressed, max_rows)
        else:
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


#: Tiempo máximo de la validación de un Parquet en su subproceso (la de 1M de filas tarda 0,5 s).
PARQUET_CHECK_TIMEOUT: Final = 120.0
#: Lo que el servidor ``forkserver`` de la API precarga para :func:`check_parquet_task` (``main.py`` lo pasa a
#: ``isolated.configure``): sin este módulo, el hijo tardaba 0,36 s en importarlo (con FastAPI detrás) en cada subida.
PARQUET_CHECK_PRELOAD: Final = ("pyarrow.parquet", "pyarrow.compute", "app.domain.uploads.files")


def _check_parquet_isolated(path: Path, max_uncompressed: int, max_rows: int | None) -> None:
    """:func:`_check_parquet` en un subproceso (``run_isolated``: ``forkserver`` en la API, unos 0,02 s).

    Defensa en profundidad (S-8 de ``.ai/sessions/2026-12-22-security-parquet-paginas``): los topes se comprueban antes
    de leer, pero si un fichero encontrara otra forma de pasarlos, el núcleo mataría al hijo (el proceso más grande del
    contenedor) y no a la API. Un hijo que muere o que no responde a tiempo deja el fichero como ilegible.
    """
    from app.integrations.util_bbdd.isolated import run_isolated

    result = run_isolated(
        "app.domain.uploads.files:check_parquet_task",
        {"path": str(path), "max_uncompressed": max_uncompressed, "max_rows": max_rows},
        timeout=PARQUET_CHECK_TIMEOUT,
    )
    if result.error is None:
        return
    if result.error.message is not None:
        raise UploadContentError(result.error.message)
    logger.warning(
        "La validación del Parquet no terminó en su subproceso",
        extra={"exc_type": result.error.exc_type, "code": result.error.code, "duration_ms": result.duration_ms},
    )
    raise UploadContentError(Msg("uploads.parquet_unreadable"))


def check_parquet_task(path: str, max_uncompressed: int, max_rows: int | None) -> None:
    """Tarea de :func:`_check_parquet_isolated` en el hijo: el rechazo viaja como mensaje público (``PublicError``)."""
    from app.integrations.util_bbdd.isolated import PublicError

    try:
        _check_parquet(Path(path), max_uncompressed, max_rows)
    except UploadContentError as exc:
        raise PublicError(code="invalid_config", msg=exc.detail or Msg("uploads.parquet_unreadable")) from None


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

    Antes de leer nada, además (``.ai/sessions/2026-12-22-correcciones-auditoria``):

    - Las filas son las de cada grupo, que son las que entrega pyarrow; el ``num_rows`` del fichero lo escribe quien lo
      hace y no tiene por qué cuadrar (S-11: decía 1 con 1 000 filas). Se usa el mayor de los dos.
    - Lo que ocuparán leídas las columnas de ancho fijo y los índices de los textos (:func:`_parquet_fixed_bytes`):
      sus páginas con diccionario o RLE declaran muy poco y se expanden al leer (S-6: 485 KB, 541 MB leídos).
    - Un ``created_by`` de parquet-mr anterior a 1.2.9 es ilegible (:func:`~app.domain.uploads.parquet_pages.pads_chunks`,
      S-7).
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
    rows = _parquet_rows(metadata)
    if max_rows is not None and max(rows, metadata.num_rows) > max_rows:
        raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
    if pads_chunks(metadata.created_by):
        raise UploadContentError(Msg("uploads.parquet_unreadable"))
    if _parquet_fixed_bytes(schema, rows) > max_uncompressed:
        raise UploadContentError(Msg("uploads.parquet_uncompressed_too_large", max_mb=max_uncompressed // _MB))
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


def _parquet_rows(metadata: Any) -> int:
    """Suma de las filas de los grupos (las que lee pyarrow); un grupo con filas negativas es ilegible."""
    counts = [metadata.row_group(i).num_rows for i in range(metadata.num_row_groups)]
    if any(count < 0 for count in counts):
        raise UploadContentError(Msg("uploads.parquet_unreadable"))
    return sum(counts)


def _parquet_bits_per_row(data_type: Any) -> int:
    """Bits que ocupa leído un valor de la columna, más uno de la máscara de nulos.

    Los textos y binarios se leen como diccionario (índice ``int32``); su contenido lo acotan las páginas y lo mide
    ``_parquet_decoded_bytes``. Los tipos *view* son 16 bytes por valor. Un tipo sin ancho conocido es ilegible: mejor
    rechazarlo que suponer cuánto ocupa (hoy solo serían los anidados, ya rechazados antes).
    """
    import pyarrow as pa

    if isinstance(data_type, pa.ExtensionType):
        return _parquet_bits_per_row(data_type.storage_type)
    if _is_text(data_type):
        return 32 + 1
    if pa.types.is_null(data_type):
        return 1
    if pa.types.is_string_view(data_type) or pa.types.is_binary_view(data_type):
        return 128 + 1
    try:
        return int(data_type.bit_width) + 1
    except ValueError:
        raise UploadContentError(Msg("uploads.parquet_unreadable")) from None


def _parquet_fixed_bytes(schema: Any, rows: int) -> int:
    """Bytes que ocuparán leídas las columnas, sin contar el contenido de los textos (ver ``_parquet_bits_per_row``)."""
    return rows * sum(_parquet_bits_per_row(field.type) for field in schema) // 8


def _is_text(data_type: Any) -> bool:
    import pyarrow as pa

    return bool(
        pa.types.is_string(data_type) or pa.types.is_large_string(data_type)
        or pa.types.is_binary(data_type) or pa.types.is_large_binary(data_type)
    )  # fmt: skip


def _parquet_decoded_bytes(path: Path, schema: Any, limit: int) -> int:
    """Bytes que ocupan las columnas leídas, sin expandir los diccionarios; para en cuanto pasa de ``limit``.

    Los textos y binarios se leen como diccionario (``read_dictionary``): su tamaño leído es la suma de las longitudes
    de los valores que indica cada fila (``take`` sobre las longitudes del diccionario), sin crear las cadenas. El
    resto de columnas, por su tamaño en memoria.
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    texts = [field.name for field in schema if _is_text(field.type)]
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
        # util_bbdd 11.2.0 rechaza al leer la primera fila con campos de más, antes de llegar a ``_csv_fields``.
        if getattr(exc, "code", None) == "TABULAR_EXTRA_FIELDS":
            raise UploadContentError(Msg("uploads.csv_extra_fields")) from None
        raise UploadContentError(Msg("uploads.unreadable", exc_type=type(exc).__name__)) from None


def _csv_fields(frame: Any) -> Any:
    """``frame`` de un CSV cuyas filas no tienen más campos que la cabecera.

    Si la primera fila los tiene, pandas toma las primeras columnas como índice y desplaza el resto: con ``id,importe``
    y ``1,10,50``, ``id`` valía ``10`` y un borrado quitaba otras filas (C-1, hotfix 2026-12-24). Con ``index_col=False``
    descartaría el campo de más en silencio. En las filas siguientes ya es un error de lectura.
    """
    import pandas as pd

    if len(frame) and not isinstance(frame.index, pd.RangeIndex):
        raise UploadContentError(Msg("uploads.csv_extra_fields"))
    return frame


def _unique_names(names: list[str]) -> list[str]:
    """``names`` sin repetidos: ``nombre``, ``nombre`` → ``nombre``, ``nombre.1``, sin usar uno que ya esté en el fichero.

    El mapeo va por nombre, así que dos columnas iguales no se podrían asignar por separado. Hasta util_bbdd 11.1.0 las
    distinguía pandas, pero antes de quitar los espacios: ``nombre`` y ``nombre `` seguían chocando.
    """
    taken = set(names)
    seen: set[str] = set()
    numbers: dict[str, int] = {}
    unique = []
    for name in names:
        candidate = name
        if name in seen:
            number = numbers.get(name, 0) + 1
            while f"{name}.{number}" in taken:
                number += 1
            numbers[name] = number
            candidate = f"{name}.{number}"
            taken.add(candidate)
        seen.add(candidate)
        unique.append(candidate)
    return unique


def _columns(frame: Any) -> Any:
    """``frame`` con los nombres de columna limpios y sin repetir; sin columnas (p. ej. una hoja vacía),
    ``NoColumnsError``."""
    if len(frame.columns) == 0:
        raise NoColumnsError(Msg("uploads.no_columns"))
    frame.columns = _unique_names([str(c).strip() for c in frame.columns])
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


def _parquet_range(book: Any) -> tuple[str, Any] | None:
    """Índice de pandas con nombre que solo está en los metadatos: su nombre y sus valores (``RangeIndex``).

    pandas no escribe como columna un índice de enteros equiespaciados (``set_index("id")`` con los ids de 1 a N): sin
    esto, ``id`` no aparecía en el fichero. Si no cuadra con las filas se ignora, como hace pyarrow.
    """
    import pandas as pd

    schema = book.schema_arrow
    for column in (schema.pandas_metadata or {}).get("index_columns", []):
        if not isinstance(column, dict) or column.get("kind") != "range" or column.get("name") is None:
            continue
        name, values = str(column["name"]), pd.RangeIndex(column["start"], column["stop"], column["step"])
        if name not in schema.names and len(values) == book.metadata.num_rows:
            return name, values
    return None


def _parquet_frame(data: Any, index: tuple[str, Any] | None, start: int = 0) -> Any:
    """``DataFrame`` de un bloque (o tabla) de pyarrow con lo que hay en el fichero (hotfix 2026-12-24).

    ``index`` es el de :func:`_parquet_range` (primera columna) y ``start``, la fila del fichero en que empieza.

    - ``ignore_metadata``: un Parquet escrito por pandas dice qué columnas eran su índice, y ``to_pandas`` las sacaba de
      las columnas: se cargaban como NULL (A-2). También pedía ``Int64``, que la carga no admite con nulos. El índice
      sin nombre (``__index_level_0__``) no es un dato y se sigue quitando.
    - ``integer_object_nulls``: un entero con nulos pasaba a ``float`` y perdía cifras por encima de 2^53 (A-1).
    """
    keep = [i for i, name in enumerate(data.schema.names) if not _UNNAMED_INDEX.fullmatch(name)]
    frame = data.select(keep).to_pandas(ignore_metadata=True, integer_object_nulls=True)
    if index is not None:
        name, values = index
        frame.insert(0, name, values[start : start + len(frame)].to_numpy())
    return frame


def _parquet_batches(book: Any, chunk_rows: int) -> Iterator[Any]:
    """``DataFrame`` de cada bloque de ``chunk_rows`` filas, con el índice seguido (como los bloques de un CSV)."""
    import pandas as pd

    start = 0
    index = _parquet_range(book)
    for batch in book.iter_batches(batch_size=chunk_rows):
        frame = _parquet_frame(batch, index, start)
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
            return _parquet_frame(book.schema_arrow.empty_table(), _parquet_range(book))
        return pd.concat(frames).iloc[:limit]


def sheet_names(path: Path) -> list[str]:
    """Hojas de un ``.xlsx``."""
    with _workbook(path) as book:
        return [str(name) for name in book.sheet_names]


def _read_xlsx(path: Path, options: ReadOptions, limit: int) -> tuple[Any, list[str]]:
    """Hoja pedida (o la primera), hasta ``limit`` filas, y las hojas del libro, de la misma apertura."""
    with _workbook(path) as book:
        sheets = [str(name) for name in book.sheet_names]
        sheet = options.sheet or sheets[0]
        if sheet not in sheets:
            raise UploadContentError(Msg("uploads.missing_sheet", sheet=sheet))
        return tabular.read_sheet(book, sheet, nrows=limit), sheets  # reutiliza la apertura del libro


def _load(path: Path, kind: Kind, options: ReadOptions, limit: int) -> tuple[Any, list[str] | None]:
    """``DataFrame`` sin comprobar sus columnas y, en un Excel, las hojas del libro (``None`` en un CSV)."""
    with _reading():
        if kind in CSV_KINDS:
            encoding, delimiter = _csv_format(path, kind, options)
            frame = tabular.read_csv(
                path, delimiter=delimiter, encoding=_codec(encoding), compressed=kind == "csv.gz", nrows=limit
            )
            return _csv_fields(frame), None
        if kind == "parquet":
            return _read_parquet(path, limit), None
        return _read_xlsx(path, options, limit)


def read_frame(path: Path, kind: Kind, options: ReadOptions, *, max_rows: int, nrows: int | None = None) -> Any:
    """``DataFrame`` del fichero (un CSV, todo texto; un Excel, el tipo de cada celda; celdas vacías → ``NULL``).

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
    encoding, delimiter = _csv_format(path, kind, options)
    rows = 0
    chunks = tabular.iter_csv(
        path, delimiter=delimiter, encoding=_codec(encoding), compressed=kind == "csv.gz", chunk_rows=chunk_rows
    )
    with closing(chunks):
        while True:
            with _reading():
                frame = next(chunks, None)
            if frame is None:
                return
            rows += len(frame)
            if rows > max_rows:
                raise UploadContentError(Msg("uploads.too_many_rows", max_rows=max_rows))
            yield _columns(_csv_fields(frame))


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
                header = _parquet_frame(book.schema_arrow.empty_table(), _parquet_range(book))
            yield _columns(header)


def describe(path: Path, kind: Kind, options: ReadOptions) -> dict[str, Any]:
    """Hojas (Excel), separador y codificación detectados (CSV y ``.csv.gz``), columnas y primeras filas para el mapeo.

    Una hoja de Excel vacía no es un error aquí: columnas vacías y la lista de hojas, para poder elegir otra (también si
    la vacía es la primera). La vista previa y la carga la siguen rechazando (``read_frame``). Un Excel se abre una sola
    vez: hojas, columnas y muestra salen de la misma apertura.
    """
    frame, sheets = _load(path, kind, options, 5)
    header = [str(c).strip() for c in frame.columns]
    try:
        frame = _columns(frame)
    except NoColumnsError:
        if sheets is None:
            raise
        return {"columns": [], "sample": [], "sheets": sheets}
    info: dict[str, Any] = {"columns": list(frame.columns), "sample": _records(frame)}
    info["renamed_columns"] = [new for new, old in zip(frame.columns, header, strict=True) if new != old]
    if sheets is not None:
        info["sheets"] = sheets
    elif kind in CSV_KINDS:
        info["encoding"], info["delimiter"] = _csv_format(path, kind, options)
    return info


#: Tiempo máximo de :func:`describe` de un Excel en su subproceso.
WORKBOOK_TIMEOUT: Final = 120.0


def describe_upload(path: Path, kind: Kind, options: ReadOptions) -> dict[str, Any]:
    """:func:`describe` para el proceso de la API: un Excel se lee en un subproceso.

    calamine reserva el rectángulo entre la primera y la última celda con datos, y si no cabe en memoria **aborta** el
    proceso: un libro de 5 KB con ``A1`` y ``XFD1048576`` pedía 549 GB y tiraba la API (A-4, hotfix 2026-12-24).

    Raises:
        UploadContentError: Como ``describe``; ``workbook_too_large`` si el subproceso muere.
    """
    if kind != "xlsx":
        return describe(path, kind, options)
    from app.integrations.util_bbdd.isolated import run_isolated

    result = run_isolated(
        "app.domain.uploads.files:describe_workbook_task",
        {"path": str(path), "sheet": options.sheet},
        timeout=WORKBOOK_TIMEOUT,
    )
    if result.error is None:
        info: dict[str, Any] = result.value
        return info
    if result.error.message is not None:
        raise UploadContentError(result.error.message)
    logger.warning(
        "La lectura del Excel no terminó en su subproceso",
        extra={"exc_type": result.error.exc_type, "code": result.error.code, "duration_ms": result.duration_ms},
    )
    died = result.error.exc_type == "ProcessDied"
    raise UploadContentError(Msg("uploads.workbook_too_large" if died else "uploads.workbook_unreadable"))


def describe_workbook_task(path: str, sheet: str | None) -> dict[str, Any]:
    """Tarea de :func:`describe_upload` en el hijo: el rechazo viaja como mensaje público (``PublicError``)."""
    from app.integrations.util_bbdd.isolated import PublicError

    try:
        return describe(Path(path), "xlsx", ReadOptions(sheet=sheet))
    except UploadContentError as exc:
        raise PublicError(code="invalid_config", msg=exc.detail or Msg("uploads.workbook_unreadable")) from None


def _records(frame: Any) -> list[list[Any]]:
    """Filas JSON (``NaN`` → ``None``, el resto como texto acotado)."""
    rows: list[list[Any]] = []
    for row in frame.itertuples(index=False):
        rows.append([None if v is None or _is_nan(v) else str(v)[:200] for v in row])
    return rows


def _is_nan(value: Any) -> bool:
    try:
        return bool(value != value)  # NaN es distinto de sí mismo
    except TypeError, ValueError:
        return False
