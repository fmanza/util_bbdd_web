"""Prueba de concepto (AUDIT_CODE): Parquet manipulados para la validación de la carga bulk.

Escribe con pyarrow un Parquet pequeño y válido y lo reescribe página a página: cambia la cabecera de página (Thrift
*compact*), el cuerpo comprimido o el pie. Recalcula los desplazamientos de cada columna para que el fichero siga siendo
legible y el fallo, si lo hay, sea el que se busca. Solo para la revisión de seguridad: los ficheros van a ``build/``.

Uso (en la imagen ``backend-dev``)::

    python gen_parquet_malo.py <carpeta de salida> [MB de la bomba, 200]

Ficheros:

- ``h1_bomba_zstd.parquet``: una fila con un binario de N MB de ceros comprimido con ZSTD (unos KB). El pie conserva los
  tamaños del fichero original (pocos bytes), así que pasa el filtro del pie.
- ``h2_falso_<códec>.parquet``: una fila ``b"x"``; la cabecera de la página declara ``uncompressed_page_size`` = 2**31-1.
- ``h3_dicc_falso.parquet``: columna con diccionario; la página de diccionario declara 2**31-1 bytes y 2**31-1 valores.
- ``h4_pie_grande.parquet``: fichero honesto de 1 fila, pero el pie declara un ``total_byte_size`` de 1 TB (control:
  el filtro del pie lo rechaza sin leer).
- ``h5_bomba.csv.gz``: control, N MB de ``a,b\\n`` repetidos en gzip.
"""

from __future__ import annotations

import gzip
import struct
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

# ---------- Thrift compact, lo justo para el pie y las cabeceras de página de Parquet ----------

STOP, TRUE, FALSE, BYTE, I16, I32, I64, DOUBLE, BINARY, LIST, SET, MAP, STRUCT = range(13)
Field = list[Any]  # [id, tipo, valor]


def _varint(data: bytes, pos: int) -> tuple[int, int]:
    shift = result = 0
    while True:
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7


def _zigzag(n: int) -> int:
    return (n >> 1) ^ -(n & 1)


def _enc_varint(n: int) -> bytes:
    out = bytearray()
    while True:
        if n < 0x80:
            out.append(n)
            return bytes(out)
        out.append((n & 0x7F) | 0x80)
        n >>= 7


def _enc_zigzag(n: int) -> bytes:
    return _enc_varint((n << 1) ^ (n >> 63))


def _read_value(data: bytes, pos: int, kind: int) -> tuple[Any, int]:
    if kind in (TRUE, FALSE):
        return kind == TRUE, pos
    if kind == BYTE:
        return data[pos], pos + 1
    if kind in (I16, I32, I64):
        raw, pos = _varint(data, pos)
        return _zigzag(raw), pos
    if kind == DOUBLE:
        return data[pos : pos + 8], pos + 8
    if kind == BINARY:
        size, pos = _varint(data, pos)
        return data[pos : pos + size], pos + size
    if kind in (LIST, SET):
        head = data[pos]
        pos += 1
        size, elem = head >> 4, head & 0x0F
        if size == 15:
            size, pos = _varint(data, pos)
        items = []
        for _ in range(size):
            if elem in (TRUE, FALSE):  # booleanos en una colección: un byte (1 verdadero)
                items.append(data[pos] == 1)
                pos += 1
            else:
                item, pos = _read_value(data, pos, elem)
                items.append(item)
        return (elem, items), pos
    if kind == STRUCT:
        return read_struct(data, pos)
    raise ValueError(f"tipo Thrift no soportado: {kind}")


def read_struct(data: bytes, pos: int) -> tuple[list[Field], int]:
    fields: list[Field] = []
    last = 0
    while True:
        head = data[pos]
        pos += 1
        kind = head & 0x0F
        if kind == STOP:
            return fields, pos
        delta = head >> 4
        if delta:
            fid = last + delta
        else:
            raw, pos = _varint(data, pos)
            fid = _zigzag(raw)
        value, pos = _read_value(data, pos, kind)
        fields.append([fid, kind, value])
        last = fid


def _write_value(kind: int, value: Any) -> bytes:
    if kind in (TRUE, FALSE):
        return b""
    if kind == BYTE:
        return bytes([value])
    if kind in (I16, I32, I64):
        return _enc_zigzag(value)
    if kind == DOUBLE:
        return bytes(value)
    if kind == BINARY:
        return _enc_varint(len(value)) + bytes(value)
    if kind in (LIST, SET):
        elem, items = value
        head = bytes([(len(items) << 4) | elem]) if len(items) < 15 else bytes([0xF0 | elem]) + _enc_varint(len(items))
        body = b"".join(bytes([1 if item else 2]) if elem in (TRUE, FALSE) else _write_value(elem, item) for item in items)
        return head + body
    if kind == STRUCT:
        return write_struct(value)
    raise ValueError(f"tipo Thrift no soportado: {kind}")


def write_struct(fields: list[Field]) -> bytes:
    out = bytearray()
    last = 0
    for fid, kind, value in fields:
        if kind in (TRUE, FALSE):
            kind = TRUE if value else FALSE
        delta = fid - last
        if 0 < delta <= 15:
            out.append((delta << 4) | kind)
        else:
            out.append(kind)
            out += _enc_zigzag(fid)
        out += _write_value(kind, value)
        last = fid
    out.append(STOP)
    return bytes(out)


def get(fields: list[Field], fid: int) -> Any:
    return next((f[2] for f in fields if f[0] == fid), None)


def put(fields: list[Field], fid: int, kind: int, value: Any) -> None:
    for field in fields:
        if field[0] == fid:
            field[1], field[2] = kind, value
            return
    fields.append([fid, kind, value])
    fields.sort(key=lambda f: f[0])


# ---------- Reescritura de un Parquet ----------

PageFn = Callable[[list[Field], bytes], tuple[list[Field], bytes]]


def rewrite(source: Path, target: Path, page_fn: PageFn, meta_fn: Callable[[list[Field]], None] | None = None) -> None:
    """Copia ``source`` en ``target`` pasando cada página por ``page_fn`` y el pie por ``meta_fn``.

    Recalcula ``data_page_offset``, ``dictionary_page_offset``, ``total_compressed_size`` de cada columna y
    ``file_offset``/``total_compressed_size`` de cada grupo de filas. **No** toca ``total_uncompressed_size`` ni
    ``total_byte_size``: el pie sigue diciendo lo del fichero original, como haría un atacante.
    """
    data = source.read_bytes()
    footer_len = struct.unpack("<I", data[-8:-4])[0]
    meta, _ = read_struct(data, len(data) - 8 - footer_len)
    out = bytearray(b"PAR1")
    for rg in get(meta, 4)[1]:
        rg_start = len(out)
        rg_compressed = 0
        for chunk in get(rg, 1)[1]:
            cmd = get(chunk, 3)
            dict_off, data_off, size = get(cmd, 11), get(cmd, 9), get(cmd, 7)
            start = dict_off if dict_off is not None and dict_off > 0 else data_off
            pos, end = start, start + size
            new_start = len(out)
            new_dict = new_data = None
            while pos < end:
                header, body_pos = read_struct(data, pos)
                body = data[body_pos : body_pos + get(header, 3)]
                pos = body_pos + get(header, 3)
                header, body = page_fn(header, body)
                if get(header, 1) == 2:  # DICTIONARY_PAGE
                    new_dict = len(out)
                elif new_data is None:
                    new_data = len(out)
                out += write_struct(header) + body
            put(cmd, 9, I64, new_data)
            if new_dict is not None:
                put(cmd, 11, I64, new_dict)
            put(cmd, 7, I64, len(out) - new_start)
            put(chunk, 2, I64, new_start)
            rg_compressed += len(out) - new_start
        put(rg, 5, I64, rg_start)
        put(rg, 6, I64, rg_compressed)
    if meta_fn:
        meta_fn(meta)
    footer = write_struct(meta)
    out += footer + struct.pack("<I", len(footer)) + b"PAR1"
    target.write_bytes(bytes(out))


def _set_codec(meta: list[Field], codec: int) -> None:
    for rg in get(meta, 4)[1]:
        for chunk in get(rg, 1)[1]:
            put(get(chunk, 3), 4, I32, codec)


CODECS = {"none": 0, "snappy": 1, "gzip": 2, "zstd": 6}
I32_MAX = 2**31 - 1


def main() -> None:
    folder = Path(sys.argv[1])
    bomb_mb = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    folder.mkdir(parents=True, exist_ok=True)
    binary = pa.schema([pa.field("b", pa.binary(), nullable=False)])
    base = {}
    for name in CODECS:
        base[name] = folder / f"_base_{name}.parquet"
        pq.write_table(
            pa.table({"b": [b"x"]}, schema=binary), base[name], compression=name, use_dictionary=False,
            write_statistics=False,
        )  # fmt: skip

    # H-1: una fila de bomb_mb MB de ceros en ZSTD; el pie dice lo del original (1 fila de 1 byte).
    size = bomb_mb * 1024 * 1024
    plain = struct.pack("<I", size) + bytes(size)  # BYTE_ARRAY plano: longitud + bytes
    zstd = pa.Codec("zstd").compress(plain, asbytes=True)
    del plain

    def bomb(header: list[Field], _body: bytes) -> tuple[list[Field], bytes]:
        put(header, 2, I32, size + 4)
        put(header, 3, I32, len(zstd))
        header[:] = [f for f in header if f[0] != 4]  # sin CRC
        return header, zstd

    rewrite(base["none"], folder / "h1_bomba_zstd.parquet", bomb, lambda meta: _set_codec(meta, CODECS["zstd"]))

    # H-2: cabecera con uncompressed_page_size = 2**31-1, con cada códec.
    def false_size(header: list[Field], body: bytes) -> tuple[list[Field], bytes]:
        put(header, 2, I32, I32_MAX)
        return header, body

    for name in CODECS:
        rewrite(base[name], folder / f"h2_falso_{name}.parquet", false_size)

    # H-3: diccionario que declara 2**31-1 bytes y 2**31-1 valores.
    text = folder / "_base_dict.parquet"
    pq.write_table(pa.table({"s": ["x"]}), text, compression="snappy", use_dictionary=True, write_statistics=False)

    def false_dict(header: list[Field], body: bytes) -> tuple[list[Field], bytes]:
        if get(header, 1) == 2:
            put(header, 2, I32, I32_MAX)
            put(get(header, 7), 1, I32, I32_MAX)
        return header, body

    rewrite(text, folder / "h3_dicc_falso.parquet", false_dict)

    # H-4: control del filtro del pie: total_byte_size de 1 TB.
    def huge_footer(meta: list[Field]) -> None:
        for rg in get(meta, 4)[1]:
            put(rg, 2, I64, 1 << 40)

    rewrite(base["snappy"], folder / "h4_pie_grande.parquet", lambda h, b: (h, b), huge_footer)

    # H-5: control con gzip.
    with gzip.open(folder / "h5_bomba.csv.gz", "wb", compresslevel=9) as handle:
        line = b"a,b\n" + b"1,2\n" * (1024 * 1024 // 4)
        for _ in range(bomb_mb):
            handle.write(line)

    for path in sorted(folder.glob("h*")):
        print(f"{path.name:28s} {path.stat().st_size:>12,d} bytes")


if __name__ == "__main__":
    main()
