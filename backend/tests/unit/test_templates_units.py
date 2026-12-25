"""Plantillas de documento (ADR-011): comprobación de Word/Excel, conversión de .dotx/.xltx, plantillas base, retoque
del Excel y detección de fallos de la plantilla Word. Los constructores de plantillas los usan también los tests API."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import docx
import pytest
from openpyxl import Workbook
from openpyxl.writer.theme import theme_xml

from app.core.errors import AppError
from app.domain.templates.errors import TemplateContentError, TemplateTypeError
from app.domain.templates.files import base_template, check_template, display_name, kind_for, untemplate
from app.integrations.util_bbdd.documentation import (
    DocumentationOptions,
    build_imprimir,
    excel_template_failed,
    word_template_failed,
)

MB = 1024 * 1024
MARKER = "PORTADA-UBW"
EXTERNAL_TEMPLATE = (
    '<Relationship Id="rIdX" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    'attachedTemplate" Target="https://malo.example/plantilla.dotm" TargetMode="External"/>'
)
EXTERNAL_LINK = (
    '<Relationship Id="rIdY" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
    'Target="https://empresa.example" TargetMode="External"/>'
)


def _text(exc: AppError) -> str:
    """Detalle en español (ADR-015: el error lleva un ``Msg``; ``str(exc)`` es la clave)."""
    return exc.detail.render("es") if exc.detail else ""


@contextmanager
def _raises(cls: type[AppError], match: str) -> Iterator[None]:
    """``pytest.raises(cls, match=...)`` sobre el detalle en español."""
    with pytest.raises(cls) as error:
        yield
    assert re.search(match, _text(error.value)), _text(error.value)


# --- constructores -----------------------------------------------------------------------------------------------


def word_template(*, marker: str = MARKER, drop_styles: tuple[str, ...] = ()) -> bytes:
    """Word válido con un párrafo marcador (``drop_styles``: estilos que se quitan para provocar G41)."""
    document = docx.Document()
    document.add_paragraph(marker)
    for name in drop_styles:
        element = document.styles[name].element
        element.getparent().remove(element)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def patch_zip(data: bytes, parts: dict[str, bytes | Callable[[bytes], bytes]]) -> bytes:
    """Copia del ZIP con partes sustituidas (``bytes``), transformadas (función) o añadidas."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as out:
        names = source.namelist()
        for name in names:
            change = parts.get(name)
            content = source.read(name)
            out.writestr(name, change(content) if callable(change) else change if change is not None else content)
        for name, change in parts.items():
            if name not in names and isinstance(change, bytes):
                out.writestr(name, change)
    return buffer.getvalue()


def add_relationship(relationship: str) -> Callable[[bytes], bytes]:
    return lambda xml: xml.replace(b"</Relationships>", relationship.encode() + b"</Relationships>")


def with_field(code: str) -> Callable[[bytes], bytes]:
    run = f"<w:r><w:instrText>{code}</w:instrText></w:r>".encode()
    return lambda xml: xml.replace(b"</w:p>", run + b"</w:p>", 1)


def _char(kind: str) -> str:
    return f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'


def _instr(text: str) -> str:
    return f'<w:r><w:instrText xml:space="preserve">{text}</w:instrText></w:r>'


def complex_field(*pieces: str) -> Callable[[bytes], bytes]:
    """Campo complejo como lo guarda Word (inicio, código en trozos, separador, resultado y fin).

    Un trozo ``"{"``/``"}"`` abre o cierra un campo anidado dentro del código.
    """
    body = "".join(_char("begin") if p == "{" else _char("end") if p == "}" else _instr(p) for p in pieces)
    run = (_char("begin") + body + _char("separate") + "<w:r><w:t>resultado</w:t></w:r>" + _char("end")).encode()
    return lambda xml: xml.replace(b"</w:p>", run + b"</w:p>", 1)


def custom_theme() -> bytes:
    """Tema de Office con ``accent1`` rojo y la fuente del cuerpo en Arial."""
    xml = theme_xml.replace('<a:srgbClr val="4F81BD"/>', '<a:srgbClr val="C00000"/>', 1)
    minor = xml.index("<a:minorFont>")
    xml = xml[:minor] + xml[minor:].replace('typeface="Calibri"', 'typeface="Arial"', 1)
    return xml.encode("utf-8")


def excel_template(*, theme: bytes | None = None) -> bytes:
    """Excel con tema propio, encabezado con imagen (``&G``), pie y página en horizontal."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.oddHeader.left.text = "Empresa&G"
    sheet.oddFooter.right.text = "Página &P"
    sheet.page_setup.orientation = "landscape"
    workbook.loaded_theme = theme or custom_theme()
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def as_office_template(data: bytes, kind: str) -> bytes:
    """El mismo documento con el tipo de parte de un ``.dotx``/``.xltx``."""
    source, target = {
        "word": (b"wordprocessingml.document.main+xml", b"wordprocessingml.template.main+xml"),
        "excel": (b"spreadsheetml.sheet.main+xml", b"spreadsheetml.template.main+xml"),
    }[kind]
    return patch_zip(data, {"[Content_Types].xml": lambda xml: xml.replace(source, target)})


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


# --- tipo y nombre -----------------------------------------------------------------------------------------------


def test_kind_and_display_name() -> None:
    assert kind_for("Corporativa.DOCX") == ("word", False)
    assert kind_for("a.dotx") == ("word", True)
    assert kind_for("a.xltx") == ("excel", True)
    with _raises(TemplateTypeError, match="macros"):
        kind_for("a.docm")
    with pytest.raises(TemplateTypeError):
        kind_for("a.pdf")
    assert display_name("..\\..\\c:/x/Plan\x07tilla.docx") == "Plantilla.docx"


# --- Word --------------------------------------------------------------------------------------------------------


def test_valid_word_template_lists_table_styles(tmp_path: Path) -> None:
    info = check_template(_write(tmp_path, "t.docx", word_template()), "word", max_uncompressed=50 * MB)

    assert info.table_style == "Table Grid"
    assert "Light Shading Accent 1" in info.table_styles


def test_word_template_without_required_styles_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "t.docx", word_template(drop_styles=("Heading 1", "No Spacing")))

    with pytest.raises(TemplateContentError) as error:
        check_template(path, "word", max_uncompressed=50 * MB)

    assert error.value.extra["missing_styles"] == ["Heading 1", "No Spacing"]
    assert "plantilla base" in _text(error.value)


def test_dotx_is_converted_to_docx(tmp_path: Path) -> None:
    path = _write(tmp_path, "t.dotx", as_office_template(word_template(), "word"))
    with _raises(TemplateContentError, match="python-docx"):
        check_template(path, "word", max_uncompressed=50 * MB)

    untemplate(path, "word", max_uncompressed=50 * MB)

    assert check_template(path, "word", max_uncompressed=50 * MB).table_style == "Table Grid"


def test_dotx_too_large_uncompressed_is_rejected_before_reading_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path, "t.dotx", as_office_template(word_template(), "word"))
    before = path.read_bytes()

    def read(*_: object, **__: object) -> bytes:
        raise AssertionError("no debe descomprimir nada")

    monkeypatch.setattr(zipfile.ZipFile, "read", read)
    with _raises(TemplateContentError, match="demasiado grande"):
        untemplate(path, "word", max_uncompressed=1024)

    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ({"word/_rels/document.xml.rels": add_relationship(EXTERNAL_TEMPLATE)}, "ficheros externos"),
        ({"word/document.xml": with_field(" DDEAUTO c:\\\\windows\\\\cmd.exe ")}, "campo DDEAUTO"),
        ({"word/document.xml": with_field(" &#68;DE x ")}, "campo DDE"),
        ({"word/document.xml": with_field(' INCLUDEPICTURE "https://x/y.png" ')}, "INCLUDEPICTURE"),
        ({"word/document.xml": complex_field(" DD", "EAUTO c:\\x ")}, "campo DDEAUTO"),  # código en dos trozos
        ({"word/document.xml": complex_field(" ddeauto x ")}, "campo DDEAUTO"),
        ({"word/document.xml": complex_field(' INCLUDE "c:/x.docx" ')}, "campo INCLUDE"),
        ({"word/document.xml": complex_field("{", " QUOTE 68 ", "}", "DE x ")}, "se calcula con otro campo"),
        (
            {
                "word/document.xml": lambda xml: xml.replace(
                    b"</w:p>", b'<w:fldSimple w:instr=" LINK Excel x "/></w:p>', 1
                )
            },
            "campo LINK",
        ),
        ({"word/embeddings/oleObject1.bin": b"OLE"}, "objetos incrustados"),
        ({"word/vbaProject.bin": b"VBA"}, "macros"),
        ({"word/document.xml": lambda xml: xml.replace(b"?>", b'?><!DOCTYPE x [<!ENTITY e "x">]>', 1)}, "DTD"),
        ({"word/document.xml": lambda xml: xml.decode("utf-8").encode("utf-16")}, "UTF-8"),
        ({"word/extra.xml": "<?xml version='1.0' encoding='utf-16be'?><a/>".encode("utf-16-be")}, "UTF-8"),
        ({"word/extra.xml": b"<?xml version='1.0' encoding='utf-7'?><a/>"}, "UTF-8"),
    ],
)
def test_unsafe_word_templates_are_rejected(
    tmp_path: Path, parts: dict[str, bytes | Callable[[bytes], bytes]], message: str
) -> None:
    path = _write(tmp_path, "t.docx", patch_zip(word_template(), parts))

    with _raises(TemplateContentError, match=message):
        check_template(path, "word", max_uncompressed=50 * MB)


def test_external_hyperlinks_and_harmless_fields_are_allowed(tmp_path: Path) -> None:
    parts: dict[str, bytes | Callable[[bytes], bytes]] = {
        "word/_rels/document.xml.rels": add_relationship(EXTERNAL_LINK),
        "word/document.xml": with_field(" PAGE "),
    }
    path = _write(tmp_path, "t.docx", patch_zip(word_template(), parts))

    assert check_template(path, "word", max_uncompressed=50 * MB).table_styles


@pytest.mark.parametrize(
    "pieces",
    [
        (" MERGEFIELD Link ",),
        (" MERGEFIELD import_date ",),
        (
            " MERGE",
            "FIELD Link ",
        ),
        (' HYPERLINK "https://empresa.example" ',),
        (" IF ", "{", " MERGEFIELD Link ", "}", ' = "x" "a" "b" '),
    ],
)
def test_only_the_field_type_counts(tmp_path: Path, pieces: tuple[str, ...]) -> None:
    """Las palabras LINK o IMPORT dentro del código (nombres de campos de combinación) no son el tipo del campo."""
    path = _write(tmp_path, "t.docx", patch_zip(word_template(), {"word/document.xml": complex_field(*pieces)}))

    assert check_template(path, "word", max_uncompressed=50 * MB).table_styles


def test_packages_that_are_not_what_they_say(tmp_path: Path) -> None:
    with _raises(TemplateContentError, match="no es un ZIP"):
        check_template(_write(tmp_path, "a.docx", b"texto"), "word", max_uncompressed=MB)
    with _raises(TemplateContentError, match="no es un Word"):
        check_template(_write(tmp_path, "b.docx", excel_template()), "word", max_uncompressed=50 * MB)
    with _raises(TemplateContentError, match="demasiado grande"):
        check_template(_write(tmp_path, "c.docx", word_template()), "word", max_uncompressed=1024)


# --- Excel -------------------------------------------------------------------------------------------------------


def test_valid_excel_template_and_xltx(tmp_path: Path) -> None:
    info = check_template(_write(tmp_path, "t.xlsx", excel_template()), "excel", max_uncompressed=50 * MB)
    assert info.table_style == "TableStyleMedium2" and "TableStyleLight1" in info.table_styles

    path = _write(tmp_path, "t.xltx", as_office_template(excel_template(), "excel"))
    untemplate(path, "excel", max_uncompressed=50 * MB)
    with zipfile.ZipFile(path) as archive:
        assert b"spreadsheetml.sheet.main+xml" in archive.read("[Content_Types].xml")
    assert check_template(path, "excel", max_uncompressed=50 * MB).table_styles


def test_unsafe_excel_templates_are_rejected(tmp_path: Path) -> None:
    with_image = custom_theme().replace(b"<a:fillStyleLst>", b'<a:fillStyleLst><a:blipFill><a:blip r:embed="rId1"/>'
                                        b"</a:blipFill>", 1)  # fmt: skip
    with _raises(TemplateContentError, match="tema"):
        check_template(_write(tmp_path, "a.xlsx", excel_template(theme=with_image)), "excel", max_uncompressed=50 * MB)
    linked = patch_zip(excel_template(), {"xl/externalLinks/externalLink1.xml": b"<externalLink/>"})
    with _raises(TemplateContentError, match="vínculos"):
        check_template(_write(tmp_path, "b.xlsx", linked), "excel", max_uncompressed=50 * MB)


@pytest.mark.parametrize("kind", ["word", "excel"])
def test_base_templates_pass_the_checks(tmp_path: Path, kind: str) -> None:
    path = _write(tmp_path, f"base.{'docx' if kind == 'word' else 'xlsx'}", base_template(kind))  # type: ignore[arg-type]

    assert check_template(path, kind, max_uncompressed=50 * MB).table_style  # type: ignore[arg-type]


# --- plantilla Word en util_bbdd ---------------------------------------------------------------------------------


def test_build_imprimir_only_adds_the_template_when_there_is_one(tmp_path: Path) -> None:
    options = DocumentationOptions(formats=("word",))

    assert "plantilla_word" not in build_imprimir(options) and "table_style" not in build_imprimir(options)
    imprimir = build_imprimir(options, word_template=tmp_path / "p.docx", table_style="Light Grid")
    assert (imprimir["plantilla_word"], imprimir["table_style"]) == (str(tmp_path / "p.docx"), "Light Grid")
    assert "plantilla_excel" not in imprimir and "table_style_excel" not in imprimir
    excel = build_imprimir(options, excel_template=tmp_path / "p.xlsx", excel_table_style="TableStyleLight9")
    assert (excel["plantilla_excel"], excel["table_style_excel"]) == (str(tmp_path / "p.xlsx"), "TableStyleLight9")


def _wrapped(inner: BaseException) -> RuntimeError:
    try:
        try:
            raise inner
        except BaseException as exc:
            raise RuntimeError("Error generando la documentación word") from exc
    except RuntimeError as outer:
        return outer


def test_word_template_failures_are_recognized_only_by_code() -> None:
    """Desde util_bbdd 7.1.0 (G64) todo fallo de plantilla lleva ``DOC_WORD_TEMPLATE_*``: sin código no cuenta."""
    from util_bbdd.exceptions import GraphvizRenderError

    assert not word_template_failed(_wrapped(KeyError("no style with name 'Heading 1'")))
    assert not word_template_failed(_wrapped(zipfile.BadZipFile("File is not a zip file")))
    assert not word_template_failed(_wrapped(GraphvizRenderError("dot")))
    assert not word_template_failed(RuntimeError("conexión rechazada"))


def _config_error(code: str) -> Exception:
    from util_bbdd.exceptions import DocumentationConfigError

    return DocumentationConfigError("texto en español que la web no lee", code=code)


@pytest.mark.parametrize(
    "code", ["DOC_WORD_TEMPLATE_NOT_FOUND", "DOC_WORD_TEMPLATE_INVALID", "DOC_WORD_TEMPLATE_MISSING_STYLES"]
)
def test_word_template_rejected_by_util_bbdd_is_recognized_by_code(code: str) -> None:
    """util_bbdd valida la plantilla al construir ``DatabaseDocumentation``; desde 6.1.0 se reconoce por ``code`` (G58)."""
    assert word_template_failed(_config_error(code))
    assert word_template_failed(_wrapped(_config_error(code)))
    assert not excel_template_failed(_config_error(code))


@pytest.mark.parametrize(
    "code",
    [
        "DOC_EXCEL_TEMPLATE_NOT_FOUND",
        "DOC_EXCEL_TEMPLATE_INVALID",
        "DOC_EXCEL_TEMPLATE_THEME_FILES",
        "DOC_EXCEL_TEMPLATE_NO_SHEETS",
    ],
)
def test_excel_template_failures_are_recognized_by_code(code: str) -> None:
    assert excel_template_failed(_config_error(code))
    assert excel_template_failed(_wrapped(_config_error(code)))
    assert not word_template_failed(_config_error(code))


def test_template_failures_ignore_the_text() -> None:
    from util_bbdd.exceptions import DocumentationConfigError

    assert not word_template_failed(DocumentationConfigError("A la plantilla Word p.docx le faltan estilos"))
    assert not excel_template_failed(DocumentationConfigError("La plantilla Excel no es un libro"))
    assert not excel_template_failed(RuntimeError("conexión rechazada"))
