"""Tamaño descomprimido que declaran las páginas de un Parquet, leído sin descomprimir nada.

El pie de un Parquet (``total_byte_size``, ``total_uncompressed_size``) lo escribe quien hace el fichero y pyarrow no
lo contrasta con las páginas: una página ZSTD de 600 MB de ceros ocupa 20 KB y el pie puede decir 24 bytes
(``.ai/sessions/2026-12-22-security-parquet-paginas``, S-1). Lo que sí se cumple es la cabecera de cada página: si una
página descomprime más de su ``uncompressed_page_size``, pyarrow la rechaza sin reservar memoria (medido con
pyarrow 26.0.1). Por eso la suma de esos tamaños es un tope de lo que se descomprimirá al leer el fichero.

Las cabeceras son Thrift *compact*: aquí hay un lector mínimo que toma los campos 1 a 3 de ``PageHeader`` (tipo,
tamaño descomprimido y comprimido) y salta los demás. Ante cualquier cosa que no entienda, :class:`PageHeaderError`:
el fichero se rechaza, nunca se acepta a ciegas.

El lector tiene que ver lo mismo que el de pyarrow (Thrift C++), o la suma no acota nada
(``.ai/sessions/2026-12-22-correcciones-auditoria``):

- Thrift C++ solo asigna un campo si llega con su tipo (``i32``) y salta el resto: aquí los campos 1 a 3 tienen que
  ser ``i32`` y aparecer una vez; si no, la cabecera es ilegible (S-5: un segundo campo 2 ``i64`` pequeño escondía una
  página de 50 MB).
- Con un ``created_by`` de parquet-mr anterior a 1.2.9 (o sin versión legible), pyarrow lee hasta 100 bytes tras cada
  fragmento de columna (PARQUET-816), donde cabe una página que este recorrido no vería: esos ficheros se rechazan
  (:func:`pads_chunks`, S-7).
"""

from __future__ import annotations

import re
from typing import Any, BinaryIO, Final

#: Tamaño máximo de una cabecera de página (el de pyarrow por defecto).
MAX_HEADER_BYTES: Final = 16 * 1024 * 1024
#: Páginas como máximo por fichero: un Parquet legítimo de 1M de filas tiene del orden de cientos (D-3).
MAX_PAGES: Final = 1_000_000
#: Primera lectura de cada cabecera (ocupan decenas de bytes; con estadísticas grandes se lee más, ×4 cada vez).
_FIRST_READ: Final = 4 * 1024
_MAX_DEPTH: Final = 32

# Tipos de Thrift compact.
_STOP, _TRUE, _FALSE, _BYTE, _I16, _I32, _I64, _DOUBLE, _BINARY, _LIST, _SET, _MAP, _STRUCT = range(13)
_INTS: Final = frozenset({_I16, _I32, _I64})
#: Campos de ``PageHeader`` que se leen: ``type``, ``uncompressed_page_size`` y ``compressed_page_size``, todos ``i32``.
_SIZE_FIELDS: Final = frozenset({1, 2, 3})
#: Versión de parquet-mr a partir de la que pyarrow no añade relleno tras cada fragmento (``PARQUET_816_FIXED_VERSION``).
_PARQUET_816_FIXED: Final = (1, 2, 9)
#: ``X.Y.Z`` seguido de fin, espacio, ``-`` o ``(``; cualquier otra cosa se trata como versión ilegible.
_VERSION: Final = re.compile(r"\s*(\d+)\.(\d+)\.(\d+)(?=$|[\s(-])")


class PageHeaderError(ValueError):
    """Cabecera de página o desplazamientos de columna que no se pueden leer o no cuadran."""


class _Truncated(Exception):
    """La cabecera no cabe en lo leído: hay que leer más."""


def _varint(data: bytes, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if pos >= len(data):
            raise _Truncated
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise PageHeaderError("varint demasiado largo")


def _zigzag(value: int) -> int:
    return (value >> 1) ^ -(value & 1)


def _need(data: bytes, end: int) -> None:
    if end > len(data):
        raise _Truncated


#: Bytes que ocupa el valor de los tipos de tamaño fijo (un booleano va en el tipo del campo).
_FIXED: Final = {_TRUE: 0, _FALSE: 0, _BYTE: 1, _DOUBLE: 8}


def _skip(data: bytes, pos: int, kind: int, depth: int) -> int:
    """Posición tras el valor de tipo ``kind`` que empieza en ``pos``."""
    if depth > _MAX_DEPTH:
        raise PageHeaderError("estructura demasiado anidada")
    if kind in _FIXED:
        end = pos + _FIXED[kind]
        _need(data, end)
        return end
    if kind in _INTS:
        return _varint(data, pos)[1]
    if kind == _BINARY:
        size, pos = _varint(data, pos)
        _need(data, pos + size)
        return pos + size
    if kind in (_LIST, _SET):
        return _skip_list(data, pos, depth)
    if kind == _MAP:
        return _skip_map(data, pos, depth)
    if kind == _STRUCT:
        return _struct(data, pos, depth + 1, None)
    raise PageHeaderError(f"tipo Thrift desconocido: {kind}")


def _skip_list(data: bytes, pos: int, depth: int) -> int:
    _need(data, pos + 1)
    size, elem = data[pos] >> 4, data[pos] & 0x0F
    pos += 1
    if size == 15:
        size, pos = _varint(data, pos)
    for _ in range(size):
        pos = pos + 1 if elem in (_TRUE, _FALSE) else _skip(data, pos, elem, depth + 1)  # booleano: un byte
    _need(data, pos)
    return pos


def _skip_map(data: bytes, pos: int, depth: int) -> int:
    size, pos = _varint(data, pos)
    if not size:
        return pos
    _need(data, pos + 1)
    key, value = data[pos] >> 4, data[pos] & 0x0F
    pos += 1
    for _ in range(size):
        pos = _skip(data, _skip(data, pos, key, depth + 1), value, depth + 1)
    return pos


def _struct(data: bytes, pos: int, depth: int, ints: dict[int, int] | None) -> int:
    """Recorre una estructura desde ``pos``; si ``ints`` no es ``None``, guarda en él sus campos enteros."""
    last = 0
    while True:
        _need(data, pos + 1)
        head = data[pos]
        pos += 1
        kind = head & 0x0F
        if kind == _STOP:
            return pos
        delta = head >> 4
        if delta:
            field = last + delta
        else:
            raw, pos = _varint(data, pos)
            field = _zigzag(raw)
        if ints is not None and field in _SIZE_FIELDS:
            if kind != _I32 or field in ints:  # Thrift C++ saltaría el de otro tipo: no se puede leer lo mismo que él
                raise PageHeaderError(f"campo {field} de la cabecera de página repetido o con otro tipo")
            raw, pos = _varint(data, pos)
            ints[field] = _zigzag(raw)
        else:
            pos = _skip(data, pos, kind, depth)
        last = field


def read_page_header(data: bytes) -> tuple[int, int, int]:
    """``(uncompressed_page_size, compressed_page_size, bytes de la cabecera)`` de la cabecera al principio de ``data``.

    Raises:
        PageHeaderError: Cabecera mal formada, sin los tamaños o con tamaños negativos, o truncada.
    """
    try:
        return _read_page_header(data)
    except _Truncated:
        raise PageHeaderError("cabecera de página truncada") from None


def _read_page_header(data: bytes) -> tuple[int, int, int]:
    ints: dict[int, int] = {}
    length = _struct(data, 0, 0, ints)
    uncompressed, compressed = ints.get(2), ints.get(3)
    if uncompressed is None or compressed is None or uncompressed < 0 or compressed < 0:
        raise PageHeaderError("cabecera de página sin tamaños válidos")
    return uncompressed, compressed, length


def _header_at(handle: BinaryIO, pos: int, end: int) -> tuple[int, int, int]:
    """Lee la cabecera en ``pos`` ampliando la lectura hasta ``MAX_HEADER_BYTES`` si no cabe."""
    window = _FIRST_READ
    while True:
        handle.seek(pos)
        data = handle.read(min(window, end - pos))
        try:
            return _read_page_header(data)
        except _Truncated:
            if len(data) < window or window >= MAX_HEADER_BYTES:
                raise PageHeaderError("cabecera de página truncada o demasiado grande") from None
            window *= 4


def pads_chunks(created_by: str | None) -> bool:
    """Si pyarrow leería hasta 100 bytes tras cada fragmento de columna (PARQUET-816, ficheros de parquet-mr < 1.2.9).

    pyarrow lo hace si la aplicación de ``created_by`` es ``parquet-mr`` y su versión es anterior a 1.2.9 o no se puede
    leer (medido con pyarrow 26.0.1: ``parquet-mr``, ``parquet-mr version abc`` y ``parquet-mr version 1.2`` lo
    activan). Aquí se es más estricto: cualquier ``created_by`` que contenga ``parquet-mr`` (sin distinguir mayúsculas)
    sin una versión ``X.Y.Z`` ≥ 1.2.9 justo tras la primera palabra ``version``.
    """
    text = (created_by or "").lower()
    if "parquet-mr" not in text:
        return False
    _, found, rest = text.partition("version")
    match = _VERSION.match(rest) if found else None
    if match is None:
        return True
    return tuple(int(part) for part in match.groups()) < _PARQUET_816_FIXED


def _chunk_range(column: Any, size: int) -> tuple[int, int]:
    """Bytes del fragmento de columna, con la regla de Arrow (``ComputeColumnChunkRange``)."""
    if column.num_values == 0:  # Arrow no lee ninguna página (un Parquet sin filas trae data_page_offset=0)
        return 0, 0
    start = column.data_page_offset
    if column.has_dictionary_page and 0 < column.dictionary_page_offset < start:
        start = column.dictionary_page_offset
    end = start + column.total_compressed_size
    if start < 4 or column.total_compressed_size <= 0 or end > size:
        raise PageHeaderError("fragmento de columna fuera del fichero")
    return start, end


def declared_uncompressed(handle: BinaryIO, size: int, metadata: Any, limit: int, *, max_pages: int = MAX_PAGES) -> int:
    """Suma del ``uncompressed_page_size`` de todas las páginas; para en cuanto pasa de ``limit``.

    Args:
        handle: Fichero abierto en binario.
        size: Su tamaño en bytes.
        metadata: ``pyarrow.parquet.FileMetaData`` del fichero (desplazamientos de cada fragmento de columna).
        limit: Bytes a partir de los cuales no hace falta seguir sumando.
        max_pages: Páginas como máximo.

    Raises:
        PageHeaderError: Una cabecera o un fragmento no se pueden leer o no cuadran, o hay más de ``max_pages``.
    """
    total = pages = 0
    for group in range(metadata.num_row_groups):
        row_group = metadata.row_group(group)
        for index in range(row_group.num_columns):
            pos, end = _chunk_range(row_group.column(index), size)
            while pos < end:
                pages += 1
                if pages > max_pages:
                    raise PageHeaderError("demasiadas páginas")
                uncompressed, compressed, length = _header_at(handle, pos, end)
                pos += length + compressed
                if pos > end:
                    raise PageHeaderError("página fuera de su fragmento de columna")
                total += uncompressed
                if total > limit:
                    return total
    return total


__all__ = [
    "MAX_HEADER_BYTES",
    "MAX_PAGES",
    "PageHeaderError",
    "declared_uncompressed",
    "pads_chunks",
    "read_page_header",
]
