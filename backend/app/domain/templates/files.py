"""Comprobación de las plantillas de documento (ADR-011) y plantillas base, sin util_bbdd.

Una plantilla de un usuario acaba en los documentos que descargan otros: además de comprobar que es un Word o un Excel
de verdad (ZIP con su parte principal, tamaño descomprimido acotado), se rechaza lo que Word o Excel podrían ejecutar
o descargar al abrirlo: macros, objetos incrustados (OLE, ActiveX), relaciones externas que no sean hipervínculos
(plantilla adjunta remota, imágenes enlazadas…), campos DDE/INCLUDE/LINK y cualquier DTD (``<!DOCTYPE``: OOXML no la
usa; sin ella no hay entidades). Los ``.dotx``/``.xltx`` se guardan como ``.docx``/``.xlsx`` (python-docx no abre
plantillas). Word: deben estar los estilos que usa util_bbdd (GAPS G41).

Mapas de trazabilidad (``trace``, documentación Markdown de util_bbdd 5.3.0): ``.toml`` o ``.json`` de 1 MB como mucho
(el límite de util_bbdd), en UTF-8 y con un objeto en la raíz. Aquí solo se comprueba la sintaxis (mensajes propios);
el esquema (todos los errores juntos) lo valida al subir ``trace_map_error`` con ``validate_trace_map`` de util_bbdd
5.7.0 (GAPS G49), desde ``service.py``.
"""

from __future__ import annotations

import html
import io
import json
import re
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Final, Literal

import docx
from docx.enum.section import WD_ORIENT
from docx.enum.style import WD_STYLE_TYPE
from openpyxl import Workbook, load_workbook

from app.domain.templates.errors import TemplateContentError, TemplateTypeError
from app.i18n import Msg
from app.integrations.util_bbdd.documentation import WORD_REQUIRED_STYLES
from app.integrations.util_bbdd.excel_template import DEFAULT_TABLE_STYLE, TABLE_STYLES, theme_is_safe

Kind = Literal["word", "excel", "trace"]
KINDS: Final[tuple[Kind, ...]] = ("word", "excel", "trace")
#: Extensión → (tipo, es una plantilla de Office que hay que convertir).
EXTENSIONS: Final[dict[str, tuple[Kind, bool]]] = {
    ".docx": ("word", False),
    ".dotx": ("word", True),
    ".xlsx": ("excel", False),
    ".xltx": ("excel", True),
    ".toml": ("trace", False),
    ".json": ("trace", False),
}
#: Extensión con la que se guarda cada tipo de Office; un mapa de trazabilidad conserva la suya (``stored_suffix``).
STORED_SUFFIX: Final[dict[str, str]] = {"word": "docx", "excel": "xlsx", "trace": "toml"}
#: Tamaño máximo de un mapa de trazabilidad: el de util_bbdd (``markdown.trace_map``).
TRACE_MAX_BYTES: Final = 1_000_000
_MACRO_EXTENSIONS: Final = frozenset({".docm", ".dotm", ".xlsm", ".xltm"})
_MAIN_PART: Final[dict[Kind, str]] = {"word": "word/document.xml", "excel": "xl/workbook.xml"}
_TEMPLATE_TYPES: Final[dict[Kind, tuple[bytes, bytes]]] = {
    "word": (b"wordprocessingml.template.main+xml", b"wordprocessingml.document.main+xml"),
    "excel": (b"spreadsheetml.template.main+xml", b"spreadsheetml.sheet.main+xml"),
}
_EMBEDDED: Final = ("/embeddings/", "/activex/", "vbaproject.bin", "/externallinks/")
_RELATIONSHIP = re.compile(r"<(?:\w+:)?Relationship\b([^>]*)>")
_ATTRIBUTE = re.compile(r"([\w:]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")
#: Piezas de los campos complejos de Word en orden: ``fldChar`` (inicio, separador, fin) y texto del código
#: (``instrText``, que Word puede partir en varios trozos).
_FIELD_TOKEN = re.compile(
    r"<(?:\w+:)?fldChar\b[^>]*?\bfldCharType\s*=\s*[\"'](begin|separate|end)[\"']"
    r"|<(?:\w+:)?instrText\b[^>]*(?<!/)>([^<]*)"
)
_INSTR_ATTR = re.compile(r"\b(?:\w+:)?instr\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")
#: Tipos de campo que leen o ejecutan algo de fuera al abrir o actualizar el documento (la primera palabra del código).
_DANGEROUS_FIELDS: Final = frozenset({"DDE", "DDEAUTO", "INCLUDE", "INCLUDETEXT", "INCLUDEPICTURE", "LINK", "IMPORT"})
_XML_ENCODING = re.compile(r"\ufeff?\s*<\?xml\b[^>]*?\bencoding\s*=\s*[\"']([^\"']*)[\"']")
_XML_ENCODINGS: Final = frozenset({"utf-8", "utf8", "us-ascii", "ascii"})
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class TemplateInfo:
    """Lo que se guarda de una plantilla comprobada: estilos de tabla elegibles y el inicial."""

    table_styles: list[str]
    table_style: str | None


def display_name(filename: str | None) -> str:
    """Nombre que se muestra: solo la última parte, sin caracteres de control y acotado (nunca es una ruta)."""
    name = PurePath((filename or "").replace("\\", "/")).name
    return _CONTROL.sub("", name).strip()[:255] or "plantilla"


def kind_for(filename: str) -> tuple[Kind, bool]:
    """Tipo de plantilla por la extensión y si hay que convertirla (``.dotx``/``.xltx``).

    Raises:
        TemplateTypeError: Extensión no admitida (las de macros, con su propio mensaje).
    """
    suffix = PurePath(filename).suffix.lower()
    if suffix in _MACRO_EXTENSIONS:
        raise TemplateTypeError(Msg("templates.macros"))
    found = EXTENSIONS.get(suffix)
    if found is None:
        raise TemplateTypeError()
    return found


def _check_uncompressed(archive: zipfile.ZipFile, max_uncompressed: int) -> None:
    """Tamaño descomprimido declarado: ``zipfile`` nunca lee de una parte más de lo que declara."""
    if sum(info.file_size for info in archive.infolist()) > max_uncompressed:
        raise TemplateContentError(Msg("templates.uncompressed_too_large"))


def untemplate(path: Path, kind: Kind, *, max_uncompressed: int) -> None:
    """Convierte en el sitio un ``.dotx``/``.xltx`` en documento (solo cambia el tipo de la parte principal).

    Raises:
        TemplateContentError: No es un ZIP o es demasiado grande descomprimido (se comprueba antes de leerlo).
    """
    if not zipfile.is_zipfile(path):
        raise TemplateContentError(Msg("templates.not_zip"))
    source, target = _TEMPLATE_TYPES[kind]
    buffer = io.BytesIO()
    with zipfile.ZipFile(path) as archive, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as out:
        _check_uncompressed(archive, max_uncompressed)
        for info in archive.infolist():
            data = archive.read(info.filename)
            if info.filename == "[Content_Types].xml":
                data = data.replace(source, target)
            out.writestr(info, data)
    path.write_bytes(buffer.getvalue())


def _attributes(raw: str) -> dict[str, str]:
    return {m.group(1).split(":")[-1]: html.unescape(m.group(2) or m.group(3) or "") for m in _ATTRIBUTE.finditer(raw)}


@dataclass
class _Field:
    code: str = ""
    open: bool = True  # recogiendo el código (hasta el separador o el fin)
    computed: bool = False  # el tipo lo da un campo anidado: no se puede saber cuál es


class _FieldCodes:
    """Reconstruye el código de cada campo complejo a partir de sus piezas, en orden y con anidamiento."""

    def __init__(self) -> None:
        self.codes: list[str | None] = []
        self._stack: list[_Field] = []

    def _close(self, field: _Field) -> None:
        if field.open:
            field.open = False
            self.codes.append(None if field.computed else field.code)

    def begin(self) -> None:
        if self._stack and self._stack[-1].open and not self._stack[-1].code.strip():
            self._stack[-1].computed = True  # un campo anidado antes del tipo: el tipo se calcula
        self._stack.append(_Field())

    def separate(self) -> None:
        if self._stack:
            self._close(self._stack[-1])

    def end(self) -> None:
        if self._stack:
            self._close(self._stack.pop())

    def text(self, instr: str) -> None:
        if not self._stack:  # ``instrText`` sin inicio: cuenta como un campo
            self._stack.append(_Field())
        if self._stack[-1].open:
            self._stack[-1].code += html.unescape(instr)

    def finish(self) -> list[str | None]:
        for field in self._stack:
            self._close(field)
        return self.codes


def _field_codes(text: str) -> list[str | None]:
    """Código de cada campo de una parte XML (``None`` si su tipo lo calcula un campo anidado).

    Los ``instrText`` sin ``fldChar`` de inicio cuentan como un campo; los ``fldSimple`` dan su ``instr``.
    """
    fields = _FieldCodes()
    for match in _FIELD_TOKEN.finditer(text):
        kind, instr = match.group(1), match.group(2)
        if kind == "begin":
            fields.begin()
        elif kind == "separate":
            fields.separate()
        elif kind == "end":
            fields.end()
        elif instr is not None:
            fields.text(instr)
    simple = [html.unescape(m.group(1) or m.group(2) or "") for m in _INSTR_ATTR.finditer(text)]
    return [*fields.finish(), *simple]


def _check_fields(text: str) -> None:
    """Rechaza los campos cuyo tipo (primera palabra del código) es peligroso o no se puede saber."""
    for code in _field_codes(text):
        if code is None:
            raise TemplateContentError(Msg("templates.computed_field"))
        words = code.split()
        if words and (field := words[0].upper()) in _DANGEROUS_FIELDS:
            raise TemplateContentError(Msg("templates.dangerous_field", field=field))


def _check_part(name: str, data: bytes) -> None:
    """DTD, relaciones externas que no son hipervínculos y campos peligrosos de una parte XML."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise TemplateContentError(Msg("templates.encoding")) from None
    declared = _XML_ENCODING.match(text)
    # Con otra codificación, Office leería un texto distinto del que se comprueba aquí.
    if "\x00" in text or (declared is not None and declared.group(1).lower() not in _XML_ENCODINGS):
        raise TemplateContentError(Msg("templates.encoding"))
    if "<!DOCTYPE" in text.upper():
        raise TemplateContentError(Msg("templates.dtd"))
    if name.endswith(".rels"):
        for match in _RELATIONSHIP.finditer(text):
            attrs = _attributes(match.group(1))
            if attrs.get("TargetMode", "").lower() == "external" and not attrs.get("Type", "").endswith("/hyperlink"):
                raise TemplateContentError(Msg("templates.external_links"))
        return
    _check_fields(text)


def _check_package(path: Path, kind: Kind, max_uncompressed: int) -> None:
    if not zipfile.is_zipfile(path):
        raise TemplateContentError(Msg("templates.not_zip"))
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        _check_uncompressed(archive, max_uncompressed)
        names = [info.filename for info in infos]
        if _MAIN_PART[kind] not in names:
            raise TemplateContentError(Msg("templates.not_word" if kind == "word" else "templates.not_excel"))
        lowered = [f"/{name.lower()}" for name in names]
        if any(marker in name for name in lowered for marker in _EMBEDDED):
            raise TemplateContentError(Msg("templates.embedded"))
        for name in names:
            if name.endswith((".xml", ".rels")):
                _check_part(name, archive.read(name))


def _word_info(path: Path) -> TemplateInfo:
    try:
        document = docx.Document(str(path))
    except Exception as exc:  # fichero del usuario: cualquier fallo de lectura es contenido no válido
        raise TemplateContentError(Msg("templates.word_unreadable")) from exc
    missing = []
    for style in WORD_REQUIRED_STYLES:
        try:
            document.styles[style]
        except KeyError:
            missing.append(style)
    if missing:
        raise TemplateContentError(
            Msg("templates.missing_styles", styles=", ".join(missing)),
            missing_styles=missing,
        )
    styles = sorted({str(s.name) for s in document.styles if s.type == WD_STYLE_TYPE.TABLE and s.name})
    return TemplateInfo(table_styles=styles, table_style="Table Grid" if "Table Grid" in styles else None)


def _excel_info(path: Path) -> TemplateInfo:
    try:
        workbook = load_workbook(path)
    except Exception as exc:  # fichero del usuario
        raise TemplateContentError(Msg("templates.excel_unreadable")) from exc
    if not workbook.worksheets:
        raise TemplateContentError(Msg("templates.excel_no_sheets"))
    if not theme_is_safe(workbook.loaded_theme):
        raise TemplateContentError(Msg("templates.excel_theme_images"))
    return TemplateInfo(table_styles=list(TABLE_STYLES), table_style=DEFAULT_TABLE_STYLE)


def check_template(path: Path, kind: Kind, *, max_uncompressed: int) -> TemplateInfo:
    """Comprueba la plantilla y devuelve sus estilos de tabla.

    Raises:
        TemplateContentError: No es del tipo declarado, es demasiado grande descomprimida, no es segura o (Word) le
            faltan estilos (``missing_styles`` en el *problem details*).
    """
    if kind == "trace":
        return _trace_info(path)
    _check_package(path, kind, max_uncompressed)
    return _word_info(path) if kind == "word" else _excel_info(path)


def stored_suffix(kind: Kind, filename: str) -> str:
    """Extensión del fichero guardado: la de Office del tipo o, en un mapa de trazabilidad, la suya (``toml``/``json``,
    que util_bbdd usa para elegir el formato)."""
    if kind == "trace":
        return "json" if PurePath(filename).suffix.lower() == ".json" else "toml"
    return STORED_SUFFIX[kind]


def _trace_info(path: Path) -> TemplateInfo:
    """Mapa de trazabilidad: tamaño, UTF-8 y sintaxis TOML o JSON con un objeto en la raíz (sin estilos de tabla)."""
    if path.stat().st_size > TRACE_MAX_BYTES:
        raise TemplateContentError(Msg("templates.trace_map_too_large", max_mb=TRACE_MAX_BYTES // 1_000_000))
    try:
        text = path.read_bytes().decode("utf-8")
        data: object = json.loads(text) if path.suffix.lower() == ".json" else tomllib.loads(text)
    except UnicodeDecodeError:
        raise TemplateContentError(Msg("templates.trace_map_not_utf8")) from None
    except (ValueError, RecursionError) as exc:  # TOMLDecodeError y JSONDecodeError son ValueError
        raise TemplateContentError(Msg("templates.trace_map_unreadable", reason=str(exc))) from None
    if not isinstance(data, dict):
        raise TemplateContentError(Msg("templates.trace_map_not_object"))
    return TemplateInfo(table_styles=[], table_style=None)


_TRACE_EXAMPLE: Final = """\
# Mapa de trazabilidad de la documentación Markdown (util_bbdd 5.3.0).
# Las referencias son texto: no se leen del disco. Las URL http(s) se enlazan.
version = 1

[tables."PEDIDOS"]                       # nombre exacto o, si no es ambiguo, sin distinguir mayúsculas
code = ["src/ventas/pedidos.py#Pedido"]
functional = ["docs/functional/ventas.md#alta-de-pedido"]
technical = ["docs/api/ventas.md"]
requirements = ["REQ-012"]
tags = ["ventas"]
notes = "Cabecera de pedido."

[tables."PEDIDOS".columns."CLIENTE_ID"]  # trazabilidad por columna
code = ["src/ventas/pedidos.py#Pedido.cliente_id"]

[views."V_PEDIDOS_ABIERTOS"]
functional = ["docs/functional/ventas.md#pedidos-abiertos"]

[routines."PROCEDURE:P_ALTA_PEDIDO"]     # TIPO:nombre
code = ["src/ventas/alta.py"]
"""


def base_template(kind: Kind) -> bytes:
    """Plantilla base: Word con todos los estilos que usa util_bbdd y en horizontal; Excel con encabezado y pie; mapa de
    trazabilidad de ejemplo en TOML."""
    if kind == "trace":
        return _TRACE_EXAMPLE.encode("utf-8")
    buffer = io.BytesIO()
    if kind == "word":
        document = docx.Document()
        section = document.sections[0]
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
        section.header.paragraphs[0].text = "Documentación de base de datos"
        document.save(buffer)
    else:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Plantilla"
        sheet.oddHeader.center.text = "&A"
        sheet.oddFooter.center.text = "Página &P de &N"
        sheet.page_setup.orientation = "landscape"
        workbook.save(buffer)
    return buffer.getvalue()
