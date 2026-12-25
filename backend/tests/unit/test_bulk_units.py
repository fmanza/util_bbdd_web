"""Fase 9: nombres y tipos de fichero, lectura (codificación, separador, límite de filas), mapeo de columnas, columnas
obligatorias y recuento por PK compuesta."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine
from util_bbdd.bulk.preview import count_matches as _count_matches
from util_bbdd.bulk.preview import required_columns as _required_columns
from util_bbdd.bulk.preview import resolve_mapping

from app.core.errors import AppError
from app.domain.runs.errors import RunParamsError
from app.domain.runs.operations import get_operation, validate_params
from app.domain.uploads.errors import UploadContentError, UploadTypeError
from app.domain.uploads.files import ReadOptions, display_name, kind_for, read_frame
from app.i18n import Msg
from app.integrations.util_bbdd.bulk import verify


def _text(exc: AppError) -> str:
    """Detalle y errores por campo en español (ADR-015: el error lleva un ``Msg``, no el texto)."""
    parts = [exc.detail.render("es")] if exc.detail else []
    parts += [e["msg"].render("es") for e in exc.extra.get("errors", []) if isinstance(e.get("msg"), Msg)]  # type: ignore[attr-defined]
    return " ".join(parts)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.csv", "passwd.csv"),
        ("C:\\Users\\x\\datos.xlsx", "datos.xlsx"),
        ("con\x00trol\x1f.csv", "control.csv"),
        ("", "fichero"),
        (None, "fichero"),
    ],
)
def test_display_name_is_never_a_path(raw: str | None, expected: str) -> None:
    assert display_name(raw) == expected


def test_kind_for() -> None:
    assert kind_for("A.CSV") == "csv" and kind_for("b.xlsx") == "xlsx"
    for bad in ("c.xls", "d.xlsm", "e.txt", "f"):
        with pytest.raises(UploadTypeError):
            kind_for(bad)


def test_read_csv_encodings_delimiters_and_limits(tmp_path: Path) -> None:
    latin = tmp_path / "latin.csv"
    latin.write_bytes("id|nombre\n1|Begoña\n".encode("cp1252"))
    big = tmp_path / "big.csv"
    big.write_text("id\n" + "\n".join(str(i) for i in range(11)) + "\n", encoding="utf-8")

    frame = read_frame(latin, "csv", ReadOptions(), max_rows=10)

    assert list(frame.columns) == ["id", "nombre"] and frame.iloc[0]["nombre"] == "Begoña"
    with pytest.raises(UploadContentError) as raised:
        read_frame(big, "csv", ReadOptions(), max_rows=10)
    assert "más de 10 filas" in _text(raised.value)
    with pytest.raises(UploadContentError):
        read_frame(latin, "csv", ReadOptions(encoding="utf-8"), max_rows=10)


def test_describe_an_empty_excel_sheet_still_lists_the_sheets(tmp_path: Path) -> None:
    """Hoja vacía (también la primera): columnas vacías y la lista de hojas, para poder elegir otra; cargarla, no."""
    from openpyxl import Workbook

    from app.domain.uploads.files import describe

    book = Workbook()
    book.active.title = "Vacía"
    datos = book.create_sheet("Datos")
    datos.append(["id", "nombre"])
    datos.append([7, "ana"])
    path = tmp_path / "libro.xlsx"
    book.save(path)

    empty = describe(path, "xlsx", ReadOptions())
    full = describe(path, "xlsx", ReadOptions(sheet="Datos"))

    assert empty == {"columns": [], "sample": [], "sheets": ["Vacía", "Datos"]}
    assert full["columns"] == ["id", "nombre"] and full["sheets"] == ["Vacía", "Datos"]
    with pytest.raises(UploadContentError) as raised:
        read_frame(path, "xlsx", ReadOptions(), max_rows=10)  # la vista previa y la carga la siguen rechazando
    assert "no tiene columnas" in _text(raised.value)
    csv = tmp_path / "vacio.csv"
    csv.write_text("", encoding="utf-8")
    with pytest.raises(UploadContentError):
        describe(csv, "csv", ReadOptions())  # un CSV vacío sigue siendo un error


def test_excel_is_opened_once_per_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Abrir el libro es lo caro (openpyxl lee toda la tabla de cadenas común): una apertura por lectura (2026-12-15)."""
    import pandas as pd
    from openpyxl import Workbook

    from app.domain.uploads import files

    book = Workbook()
    book.active.title = "Vacía"
    datos = book.create_sheet("Datos")
    datos.append(["id", "nombre"])
    datos.append([7, "ana"])
    path = tmp_path / "libro.xlsx"
    book.save(path)
    opened: list[str] = []
    real = pd.ExcelFile

    def counting(*args: object, **kwargs: object) -> pd.ExcelFile:
        opened.append(str(kwargs.get("engine")))
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(pd, "ExcelFile", counting)

    files.describe(path, "xlsx", ReadOptions(sheet="Datos"))
    files.describe(path, "xlsx", ReadOptions())  # hoja vacía: las hojas salen de la misma apertura
    frame = files.read_frame(path, "xlsx", ReadOptions(sheet="Datos"), max_rows=10)

    assert opened == [files.XLSX_ENGINE] * 3
    assert frame.to_dict("records") == [{"id": 7, "nombre": "ana"}]
    with pytest.raises(UploadContentError) as missing:
        files.read_frame(path, "xlsx", ReadOptions(sheet="Otra"), max_rows=10)
    assert "Otra" in _text(missing.value)
    broken = tmp_path / "roto.xlsx"
    broken.write_bytes(b"PK\x03\x04no es un libro")
    with pytest.raises(UploadContentError) as unreadable:
        files.describe(broken, "xlsx", ReadOptions())
    assert "No se pudo abrir el libro" in _text(unreadable.value)


def _types_book(path: Path) -> None:
    """Tipos de celda que llegan a la carga (M1 de la sesión 2026-12-15-rendimiento-excel-recuentos)."""
    import datetime as dt

    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.append(["entero", "decimal", "fecha", "fecha_hora", "flag", "texto_ceros", "vacio", "formula", "mixto"])
    sheet.append([1, 1.5, dt.date(2026, 1, 31), dt.datetime(2026, 1, 31, 13, 45, 7), True, "00123", None, "=A2*2", "a"])
    sheet.append([None, None, None, None, None, None, None, None, 3.25])
    sheet.append([4, -2.0, dt.date(2000, 2, 29), dt.datetime(2000, 2, 29, 23, 59, 59), False, "Begoña €", "", None, 7])
    book.save(path)


def test_calamine_reads_the_same_frame_as_openpyxl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``XLSX_ENGINE`` = calamine (3.1.0): mismo DataFrame (columnas, dtypes y valores) que openpyxl."""
    import pandas as pd

    from app.domain.uploads import files

    path = tmp_path / "tipos.xlsx"
    _types_book(path)
    calamine = files.read_frame(path, "xlsx", ReadOptions(), max_rows=10)
    monkeypatch.setattr(files, "XLSX_ENGINE", "openpyxl")
    openpyxl = files.read_frame(path, "xlsx", ReadOptions(), max_rows=10)

    assert files.XLSX_ENGINE == "openpyxl" and calamine is not openpyxl
    pd.testing.assert_frame_equal(calamine, openpyxl)


def test_a_workbook_with_xml_entities_is_rejected(tmp_path: Path) -> None:
    """calamine no expande entidades XML (billion laughs): el libro no se lee, sin tardar."""
    import time
    import zipfile

    from openpyxl import Workbook

    from app.domain.uploads.files import describe

    book = Workbook()
    book.active.append(["id"])
    book.active.append(["valor"])
    plain = tmp_path / "plano.xlsx"
    book.save(plain)
    laughs = '<!ENTITY a "aaaaaaaaaa">' + "".join(
        f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(8)
    )
    hostile = tmp_path / "entidades.xlsx"
    with zipfile.ZipFile(plain) as zin, zipfile.ZipFile(hostile, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                text = data.decode().removeprefix('<?xml version="1.0" encoding="UTF-8"?>')
                data = (
                    (f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE worksheet [{laughs}]>{text}')
                    .replace("<t>valor</t>", "<t>&i;</t>")
                    .encode()
                )
            zout.writestr(item, data)

    start = time.perf_counter()
    with pytest.raises(UploadContentError):
        describe(hostile, "xlsx", ReadOptions())
    assert time.perf_counter() - start < 5


def test_resolve_mapping_by_name_and_explicit() -> None:
    """Contrato de util_bbdd 7.1.0 (G67) del que depende la vista previa de la web."""
    resolved, unknown, missing = resolve_mapping(["ID", "Nombre", "otra"], ["id", "nombre", "email"], {})
    assert resolved == {"ID": "id", "Nombre": "nombre"} and unknown == [] and missing == []

    resolved, unknown, _ = resolve_mapping(
        ["cliente", "mail"], ["id", "nombre", "email"], {"cliente": "NOMBRE", "mail": "x"}
    )
    assert resolved == {"cliente": "nombre"} and unknown == ["x"]
    assert resolve_mapping(["a"], ["a"], {"b": "a"})[2] == ["b"]


def test_required_columns_skip_defaults_nullables_and_autoincrement() -> None:
    meta = MetaData()
    table = Table(
        "t", meta,
        Column("id", Integer, primary_key=True),
        Column("nombre", String(10), nullable=False),
        Column("alta", String(10), nullable=False, server_default="x"),
        Column("nota", String(10)),
    )  # fmt: skip

    assert _required_columns(table) == ["nombre"]


def test_count_matches_with_composite_key() -> None:
    engine = create_engine("sqlite://")
    meta = MetaData()
    table = Table("l", meta, Column("a", Integer, primary_key=True), Column("b", Integer, primary_key=True))
    meta.create_all(engine)
    with engine.begin() as connection:
        connection.execute(table.insert(), [{"a": 1, "b": 1}, {"a": 1, "b": 2}, {"a": 2, "b": 1}])

    distinct = [(i, i) for i in range(10, 400)] + [(1, 1), (1, 2)]  # más de un lote (200 con PK compuesta)
    repeated = [(1, 1), (1, 2), (9, 9)] * 150  # claves repetidas en lotes distintos: cuentan una vez

    assert _count_matches(engine, table, distinct, ["a", "b"]) == 2
    assert _count_matches(engine, table, repeated, ["a", "b"]) == 2
    assert _count_matches(engine, table, [], ["a"]) == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"upload": "x", "target_connection": "d", "table": "t", "operation": "insert"},
        {"upload": "01JABCDEFGHJKMNPQRSTVWXYZ0", "target_connection": "d", "table": "s.t", "operation": "insert"},
        {"upload": "01JABCDEFGHJKMNPQRSTVWXYZ0", "target_connection": "d", "table": "t", "operation": "merge"},
        {"upload": "01JABCDEFGHJKMNPQRSTVWXYZ0", "target_connection": "d", "table": "t", "operation": "insert",
         "mapping": {"a\x00": "b"}},
        {"upload": "01JABCDEFGHJKMNPQRSTVWXYZ0", "target_connection": "d", "table": "t", "operation": "insert",
         "delimiter": "::"},
    ],
)  # fmt: skip
def test_preview_params_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(RunParamsError):
        validate_params(get_operation("bulk_preview"), bad)


@pytest.mark.parametrize(
    ("operation", "before", "after", "committed", "matches", "expected"),
    [
        ("insert", 10, 13, 3, None, True),
        ("insert", 10, 12, 3, None, False),  # una fila no llegó: el contador de util_bbdd no cuadra
        ("update", 10, 10, 5, 4, True),
        ("update", 10, 11, 5, 4, False),
        ("delete", 10, 7, 5, 3, True),  # dos claves del fichero no existían: cuentan como enviadas
        ("delete", 10, 8, 5, 3, False),
        ("delete", 10, 7, 5, None, None),
    ],
)
def test_verify_compares_the_target_count_with_util_bbdd(
    operation: str, before: int, after: int, committed: int, matches: int | None, expected: bool | None
) -> None:
    assert verify(operation, before, after, committed, matches) is expected  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("plan", "expected"),
    [
        ({"workers": 4, "atomic": False}, False),
        ({"workers": 1, "atomic": True}, True),
        ({"workers": 1, "atomic": False}, False),  # p. ej. commit_every_n_chunks: manda util_bbdd
        ({"workers": 4}, False),  # vista previa anterior a la 1.5.0: por los hilos
        ({"workers": 1}, True),
        (None, True),
    ],
)
def test_plan_atomic_comes_from_util_bbdd(plan: dict[str, object] | None, expected: bool) -> None:
    from app.domain.runs.bulks import plan_atomic

    assert plan_atomic({"parallel": plan}) is expected


def test_require_atomic_is_passed_to_util_bbdd() -> None:
    """Sin aceptar la no atomicidad, util_bbdd fuerza un hilo aunque su plan cambie entre la vista previa y la carga."""
    from app.integrations.util_bbdd.bulk import BulkOptions, _parallel

    assert _parallel(BulkOptions(table="t", operation="insert")) is None
    strict = _parallel(BulkOptions(table="t", operation="insert", parallel=True, require_atomic=True))
    loose = _parallel(BulkOptions(table="t", operation="insert", parallel=True))
    assert (strict.mode, strict.require_atomic, loose.require_atomic) == ("auto", True, False)


def _sqlite_target(tmp_path: Path) -> tuple[object, Path]:
    import sqlite3

    from app.integrations.util_bbdd.bulk import Target
    from app.integrations.util_bbdd.catalog import build_params

    database = tmp_path / "destino.db"
    con = sqlite3.connect(database)
    con.execute("CREATE TABLE clientes (id INTEGER PRIMARY KEY, nombre TEXT)")
    con.execute("INSERT INTO clientes VALUES (1, 'ana')")
    con.commit()
    con.close()
    return Target("sqlite", build_params("sqlite", {"database": str(database)}), None), database


def test_cancelled_atomic_load_is_undone_entirely(tmp_path: Path) -> None:
    """G1 con util_bbdd real: cancelar tras el primer lote de una carga de una sola transacción no deja nada."""
    import sqlite3

    import pandas as pd

    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview, run_bulk
    from app.integrations.util_bbdd.progress import RunProgress

    target, database = _sqlite_target(tmp_path)
    frame = pd.DataFrame({"id": range(2, 12), "nombre": [f"n{i}" for i in range(10)]})
    options = BulkOptions(table="clientes", operation="insert", chunk_size=2)
    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]
    reported: list[tuple[str, int | None]] = []
    progress = RunProgress(
        lambda message, pct: reported.append((message, pct)),
        lambda: any(pct for _, pct in reported),  # cancela en cuanto hay filas enviadas
        ["rows"],
        {"rows": "Filas"},
        poll_seconds=0,
        total=10,  # por bloques util_bbdd no sabe el total: lo da la vista previa
    )

    result = run_bulk(
        target, frame, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o",  # type: ignore[arg-type]
        progress=progress,
    )  # fmt: skip

    assert reported[0] == ("Filas: 0 de 10 (clientes)", 0) and reported[1][0] == "Filas: 2 de 10 (clientes)"
    assert (result["cancelled"], result["error"], result["committed"], result["verified"]) == (True, None, 0, None)
    assert result["target_rows_before"] == result["target_rows_after"] == 1
    con = sqlite3.connect(database)
    try:
        assert con.execute("SELECT COUNT(*) FROM clientes").fetchone() == (1,)
    finally:
        con.close()


def _result(
    operation: str, rows: int, committed: int, rejected: int, before: int, after: int | None
) -> dict[str, object]:
    return {"operation": operation, "rows": rows, "committed": committed, "rejected": rejected,
            "target_rows_before": before, "target_rows_after": after, "verified": None}  # fmt: skip


@pytest.mark.parametrize(
    ("result", "applied", "message"),
    [
        # Caso real: todas las filas con PK duplicada; util_bbdd las cuenta como confirmadas (G37).
        (_result("insert", 400, 400, 400, 7386111, 7386111), 0,
         "INSERT terminado sin cargar ninguna fila: las 400 se apartaron en rechazos.csv"),
        (_result("insert", 3, 3, 1, 10, 12), 2, "INSERT terminado: 2 filas insertadas, 1 filas apartadas en rechazos.csv"),
        (_result("delete", 5, 5, 0, 10, 7), 3, "DELETE terminado: 3 filas borradas"),
        (_result("update", 5, 5, 1, 10, 10), 4,
         "UPDATE terminado: 4 filas actualizadas (enviadas sin rechazo), 1 filas apartadas en rechazos.csv"),
        (_result("insert", 0, 0, 0, 10, 10), 0, "INSERT terminado: 0 filas insertadas"),
        # Sin recuento posterior (read_timeout): lo que util_bbdd confirmó, menos las apartadas.
        (_result("delete", 5, 5, 1, 10, None), 4,
         "DELETE terminado: 4 filas borradas, 1 filas apartadas en rechazos.csv; no se pudo contar el destino tras la "
         "carga (¿read_timeout de la conexión?): compruébalo en la tabla"),

        # Sin recuentos, un borrado no pasa de las coincidencias por PK: las claves inexistentes no borran nada.
        ({**_result("delete", 2, 2, 0, None, None), "matches": 1, "verify_counts": False}, 1,
         "DELETE terminado: 1 filas borradas; sin comprobar el recuento del destino (desactivado en la vista previa)"),
        ({**_result("delete", 5, 5, 1, 10, None), "matches": 5}, 4,
         "DELETE terminado: 4 filas borradas, 1 filas apartadas en rechazos.csv; no se pudo contar el destino tras la "
         "carga (¿read_timeout de la conexión?): compruébalo en la tabla"),
    ],
)  # fmt: skip
def test_bulk_message_counts_applied_rows_not_committed(result: dict[str, object], applied: int, message: str) -> None:
    from app.jobs.operations.bulk import applied_rows, result_message

    assert applied_rows(result) == applied
    assert result_message(result) == message


def test_failed_count_after_the_load_leaves_it_unverified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hotfix: el recuento tras una carga ya confirmada falla (read_timeout de MariaDB): resultado sin verificar."""
    import sqlite3

    import pandas as pd

    from app.integrations.util_bbdd import bulk
    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview, run_bulk
    from app.jobs.operations.bulk import applied_rows, result_message

    target, database = _sqlite_target(tmp_path)
    frame = pd.DataFrame({"id": [2, 3], "nombre": ["eva", "luis"]})
    options = BulkOptions(table="clientes", operation="insert")
    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]
    real_count = bulk._count
    calls: list[int] = []

    def count(engine: object, table: object) -> int:
        calls.append(1)
        if len(calls) == 2:  # el de después de cargar
            raise TimeoutError("Lost connection to server during query")
        return real_count(engine, table)

    monkeypatch.setattr(bulk, "_count", count)
    result = run_bulk(target, frame, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o")  # type: ignore[arg-type]

    assert (result["error"], result["committed"], result["target_rows_before"]) == (None, 2, 1)
    assert (result["target_rows_after"], result["verified"]) == (None, None)
    assert applied_rows(result) == 2
    assert result_message(result) == (
        "INSERT terminado: 2 filas insertadas; no se pudo contar el destino tras la carga (¿read_timeout de la "
        "conexión?): compruébalo en la tabla"
    )
    con = sqlite3.connect(database)
    try:
        assert con.execute("SELECT COUNT(*) FROM clientes").fetchone() == (3,)
    finally:
        con.close()


@pytest.mark.parametrize(
    ("operation", "frame_rows", "applied", "left"),
    [
        ("insert", {"id": [2, 3], "nombre": ["eva", "luis"]}, 2, 3),
        ("delete", {"id": [1]}, 1, 0),
        ("delete", {"id": [1, 98]}, 1, 0),  # la clave 98 no existe: no cuenta como borrada
    ],
)
def test_without_verify_counts_the_target_table_is_never_counted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    frame_rows: dict[str, list[object]],
    applied: int,
    left: int,
) -> None:
    """«Comprobar el recuento del destino» desactivado (3.1.0): sin COUNT(*) en la vista previa ni en la carga; las
    coincidencias por PK de un delete se siguen contando (``MatchesChangedError``)."""
    import sqlite3

    import pandas as pd

    from app.integrations.util_bbdd import bulk
    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview, run_bulk
    from app.jobs.operations.bulk import applied_rows, result_message

    target, database = _sqlite_target(tmp_path)
    frame = pd.DataFrame(frame_rows)
    options = BulkOptions(table="clientes", operation=operation, verify_counts=False)  # type: ignore[arg-type]

    def never(engine: object, table: object) -> int:
        raise AssertionError("COUNT(*) del destino con verify_counts=False")

    monkeypatch.setattr(bulk, "_count", never)
    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]
    result = run_bulk(
        target, frame, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o",  # type: ignore[arg-type]
        expected_matches=preview["matches"],
    )  # fmt: skip

    assert (preview["target_rows"], preview["verify_counts"], preview["errors"]) == (None, False, [])
    assert [h["code"] for h in preview["performance_hints"]] == []
    assert preview["matches"] == (1 if operation == "delete" else 0)  # en un insert, informativo
    assert (result["target_rows_before"], result["target_rows_after"], result["verified"]) == (None, None, None)
    assert (result["error"], result["verify_counts"], applied_rows(result)) == (None, False, applied)
    assert result_message(result).endswith("; sin comprobar el recuento del destino (desactivado en la vista previa)")
    con = sqlite3.connect(database)
    try:
        assert con.execute("SELECT COUNT(*) FROM clientes").fetchone() == (left,)
    finally:
        con.close()


def test_a_slow_count_of_the_target_is_hinted_in_the_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``target_count_slow`` con el tiempo medido del recuento de la vista previa, a partir de SLOW_COUNT_SECONDS."""
    import pandas as pd

    from app.integrations.util_bbdd import bulk
    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview, count_hints

    target, _ = _sqlite_target(tmp_path)
    frame = pd.DataFrame({"id": [2], "nombre": ["eva"]})
    monkeypatch.setattr(bulk, "_timed_count", lambda engine, table: (23_161_133, 8.7))

    preview = build_bulk_preview(
        target, frame, BulkOptions(table="clientes", operation="insert"),  # type: ignore[arg-type]
        outputs_dir=tmp_path / "p", work_dir=tmp_path / "w",
    )  # fmt: skip

    assert (preview["target_rows"], preview["verify_counts"]) == (23_161_133, True)
    assert {"code": "target_count_slow", "params": {"seconds": 9}} in preview["performance_hints"]
    assert count_hints(bulk.SLOW_COUNT_SECONDS - 0.1) == [] and count_hints(None) == []


def test_bulk_documents_before_and_after_verify_counts_validate() -> None:
    """Documentos guardados antes de la 3.1.0 (sin ``verify_counts``) y sin recuentos (con ``verify_counts=false``)."""
    from app.api.v1.schemas_bulk import BulkResultOut

    plan = {"workers": 1}
    old = BulkResultOut.model_validate(
        {
            "operation": "insert",
            "table": "t",
            "rows": 1,
            "target_rows_before": 1,
            "target_rows_after": 2,
            "parallel": plan,
        }
    )
    new = BulkResultOut.model_validate(
        {"operation": "insert", "table": "t", "rows": 1, "target_rows_before": None, "target_rows_after": None,
         "verify_counts": False, "parallel": plan}
    )  # fmt: skip

    assert (old.verify_counts, old.target_rows_before) == (True, 1)
    assert (new.verify_counts, new.target_rows_before, new.verified) == (False, None, None)


def test_an_excel_is_read_once_per_run_and_left_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """La vista previa y la carga recorren el fichero 2 o 3 veces. Un Excel se lee una vez (medido el 2026-12-11: 5 s
    por lectura de 100 000 filas) y la carga no modifica el ``DataFrame`` que se reutiliza; un CSV se vuelve a abrir."""
    from openpyxl import Workbook

    from app.domain.runs.operations import BulkPreviewParams
    from app.integrations.util_bbdd.bulk import build_bulk_preview, run_bulk
    from app.jobs.operations import bulk as job

    book = Workbook()
    for row in (["ID", "Nombre"], [1, "ANA"], [2, "eva"]):
        book.active.append(row)
    path = tmp_path / "libro.xlsx"
    book.save(path)
    target, database = _sqlite_target(tmp_path)
    opened: list[str] = []
    real_iter = job.iter_frames
    monkeypatch.setattr(job, "iter_frames", lambda p, kind, *a, **k: opened.append(kind) or real_iter(p, kind, *a, **k))
    params = BulkPreviewParams.model_validate({
        "upload": "01ARZ3NDEKTSV4RRFFQ69G5FAV", "target_connection": "destino", "table": "clientes",
        "operation": "insert", "mapping": {"ID": "id", "Nombre": "nombre"}, "on_error": "isolate",
    })  # fmt: skip
    ctx = SimpleNamespace(settings=SimpleNamespace(bulk_max_rows=10))
    frames = job._frames(ctx, params, path, "xlsx")  # type: ignore[arg-type]
    options = job._options(params)

    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]
    result = run_bulk(target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o")  # type: ignore[arg-type]

    assert opened == ["xlsx"]
    (kept,) = list(frames())
    assert kept.equals(read_frame(path, "xlsx", ReadOptions(), max_rows=10)) and list(kept.columns) == ["ID", "Nombre"]
    assert (preview["matches"], result["rows"], result["rejected"], result["target_rows_after"]) == (1, 2, 1, 2)
    csv = tmp_path / "f.csv"
    csv.write_text("ID,Nombre\n3,leo\n", encoding="utf-8")
    again = job._frames(ctx, params, csv, "csv")  # type: ignore[arg-type]
    list(again()), list(again())
    assert opened == ["xlsx", "csv", "csv"] and database.exists()


@pytest.mark.parametrize(
    ("operation", "workers", "warned"),
    [("update", 1, False), ("update", 4, True), ("delete", 4, True), ("insert", 4, False)],
)
def test_memory_warning_only_when_the_load_joins_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str, workers: int, warned: bool
) -> None:
    """El INSERT, aun en paralelo, y cualquier plan de un hilo van por bloques: no hay nada que avisar."""
    import json
    import logging

    from app.domain.runs.bulks import PREVIEW_PATH
    from app.jobs.operations import bulk as job

    path = tmp_path / "f.csv"
    path.write_text("id\n1\n", encoding="utf-8")
    monkeypatch.setattr(job, "PARALLEL_MEMORY_WARNING_BYTES", 0)
    monkeypatch.setattr(job, "_source", lambda ctx, p: (path, "csv", {}))
    monkeypatch.setattr(job, "_frames", lambda *a: None)
    monkeypatch.setattr(
        job, "build_bulk_preview", lambda *a, **k: {"rows": 1, "errors": [], "parallel": {"workers": workers}}
    )
    ctx = SimpleNamespace(
        params={"upload": "01ARZ3NDEKTSV4RRFFQ69G5FAV", "target_connection": "destino", "table": "t",
                "operation": operation, "parallel": True},
        run_dir=tmp_path, logger=logging.getLogger("test"), progress=lambda *a, **k: None,
        connection_params=lambda alias: ("sqlite", {}),
    )  # fmt: skip

    job.run_preview(ctx)  # type: ignore[arg-type]

    assert json.loads((tmp_path / PREVIEW_PATH).read_text(encoding="utf-8"))["memory_warning"] is warned


def test_performance_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avisos de la vista previa: pymssql en el INSERT de SQL Server y, sin «Paralelo», el plan que daría util_bbdd."""
    from util_bbdd.bulk import BulkCrud

    from app.integrations.util_bbdd.bulk import BulkOptions, performance_hints

    sqlite = create_engine("sqlite://")
    insert, ticked = (
        BulkOptions(table="t", operation="insert"),
        BulkOptions(table="t", operation="insert", parallel=True),
    )
    pymssql = SimpleNamespace(dialect=SimpleNamespace(name="mssql", driver="pymssql"))
    pyodbc = SimpleNamespace(dialect=SimpleNamespace(name="mssql", driver="pyodbc"))

    assert performance_hints(sqlite, insert, 1_000_000) == []  # SQLite: siempre en serie
    assert performance_hints(pymssql, ticked, 10) == [{"code": "sqlserver_pymssql", "params": {}}]
    assert performance_hints(pymssql, BulkOptions(table="t", operation="delete", parallel=True), 10) == []
    # util_bbdd 7.2.0 (G76): el UPDATE de pymssql va por OPENJSON, a la par que pyodbc; ya no avisa.
    assert performance_hints(pymssql, BulkOptions(table="t", operation="update", parallel=True), 10) == []
    assert performance_hints(pyodbc, ticked, 10) == []
    monkeypatch.setattr(BulkCrud, "parallel_plan", lambda self, operation, rows: SimpleNamespace(workers=4))
    assert performance_hints(sqlite, insert, 10) == [{"code": "parallel_available", "params": {"workers": 4}}]
    assert performance_hints(sqlite, ticked, 10) == []  # marcado: el plan ya está en la vista previa

    def failing(self: object, operation: str, rows: int) -> object:
        raise ConnectionError("host:5432")

    monkeypatch.setattr(BulkCrud, "parallel_plan", failing)
    assert performance_hints(sqlite, insert, 10) == []  # un aviso no hace fallar la vista previa


def test_performance_hints_update_strategy() -> None:
    """W-15.1 (G72): la estrategia del UPDATE de ``BulkPreview.update_strategy`` da su aviso; solo en el UPDATE."""
    from util_bbdd.bulk import BulkUpdateStrategy

    from app.integrations.util_bbdd.bulk import BulkOptions, performance_hints

    pg = SimpleNamespace(dialect=SimpleNamespace(name="postgresql", driver="psycopg"))
    update = BulkOptions(table="t", operation="update", parallel=True)

    def hints(strategy: BulkUpdateStrategy | None, options: BulkOptions = update) -> list[dict[str, object]]:
        return performance_hints(pg, options, 10, update_strategy=strategy)

    missing = BulkUpdateStrategy("row_by_row", "BULK_UPDATE_TEMP_PRIVILEGE_MISSING", privilege="TEMP")
    assert hints(missing) == [{"code": "update_row_by_row", "params": {"privilege": "TEMP"}}]
    unverified = BulkUpdateStrategy(
        "staging", "BULK_UPDATE_PRIVILEGE_UNVERIFIED", verified=False, privilege="CREATE TEMPORARY TABLES"
    )
    assert hints(unverified) == [
        {"code": "update_privilege_unverified", "params": {"privilege": "CREATE TEMPORARY TABLES"}}
    ]
    assert hints(BulkUpdateStrategy("executemany", "BULK_UPDATE_OPENJSON_UNAVAILABLE")) == [
        {"code": "update_openjson_unavailable", "params": {}}
    ]
    # Por conjuntos, o sin otra vía (Oracle, SQLite): sin aviso.
    assert hints(BulkUpdateStrategy("staging", "BULK_UPDATE_STAGING_AVAILABLE", privilege="TEMP")) == []
    assert hints(BulkUpdateStrategy("executemany", "BULK_UPDATE_DIALECT_WITHOUT_STAGING")) == []
    assert hints(None) == []
    # Solo en el UPDATE, aunque llegara una estrategia.
    assert hints(missing, BulkOptions(table="t", operation="delete", parallel=True)) == []


def test_previews_saved_before_the_hints_still_read() -> None:
    from app.api.v1.schemas_bulk import BulkPreviewOut

    saved = {
        "table": "t", "operation": "insert", "rows": 1, "columns": ["id"], "mapping": {"id": "id"}, "errors": [],
        "matches": 0, "target_rows": 0, "parallel": {"workers": 1}, "sample": [["1"]], "sql_file": None,
        "target_engine": "sqlite", "structure_hash": "h",
    }  # fmt: skip
    assert BulkPreviewOut.model_validate(saved).performance_hints == []


@pytest.mark.parametrize(
    ("name", "driver", "operation", "prefetch"),
    [
        ("mssql", "pymssql", "insert", True),
        ("mssql", "pymssql", "update", False),
        ("mssql", "pyodbc", "insert", False),
        ("mysql", "pymysql", "insert", False),
        ("mariadb", "mariadbconnector", "insert", False),
    ],
)
def test_prefetch_only_where_it_was_measured_to_win(name: str, driver: str, operation: str, prefetch: bool) -> None:
    """``prefetch_blocks`` solo en el INSERT con pymssql: el único caso con al menos un 5 % en 3 repeticiones."""
    from app.integrations.util_bbdd.bulk import BulkOptions, _prefetch

    engine = SimpleNamespace(dialect=SimpleNamespace(name=name, driver=driver))
    assert _prefetch(engine, BulkOptions(table="t", operation=operation)) is prefetch  # type: ignore[arg-type]


def test_the_load_passes_prefetch_to_util_bbdd(tmp_path: Path) -> None:
    from app.integrations.util_bbdd.bulk import BulkOptions, _bulk_crud

    crud, sink = _bulk_crud(create_engine("sqlite://"), BulkOptions(table="t", operation="insert"), tmp_path)
    sink.close()
    assert crud.options.batch.prefetch_blocks is False


def test_override_identity_is_passed_only_to_the_insert() -> None:
    from app.integrations.util_bbdd.bulk import BulkOptions, _call

    calls: list[tuple[str, dict[str, object]]] = []
    crud = SimpleNamespace(
        bulk_insert_from_df=lambda df, table, **kw: calls.append(("insert", kw)),
        bulk_update_from_df=lambda df, table, **kw: calls.append(("update", kw)),
        bulk_delete_from_df=lambda df, table, **kw: calls.append(("delete", kw)),
    )

    _call(crud, BulkOptions(table="t", operation="insert", override_identity=True), None, "t", dry_run=True)
    _call(crud, BulkOptions(table="t", operation="update", override_identity=True), None, "t", dry_run=True)

    assert calls == [
        ("insert", {"override_identity": True, "exclude_autoincrement_pk": False, "dry_run": True}),
        ("update", {"dry_run": True}),
    ]


def test_exclude_autoincrement_pk_is_passed_only_to_the_insert() -> None:
    from app.integrations.util_bbdd.bulk import BulkOptions, _call

    calls: list[dict[str, object]] = []
    crud = SimpleNamespace(bulk_insert_from_df=lambda df, table, **kw: calls.append(kw))

    _call(crud, BulkOptions(table="t", operation="insert", exclude_autoincrement_pk=True), None, "t", dry_run=True)

    assert calls == [{"override_identity": False, "exclude_autoincrement_pk": True, "dry_run": True}]


def test_autoincrement_pk_uses_the_util_bbdd_criterion() -> None:
    """``is_identity_pk`` de util_bbdd: ``autoincrement is True`` o con ``identity`` (no ``"auto"``, como SQLite)."""
    from sqlalchemy import Identity

    from app.integrations.util_bbdd.bulk import BulkOptions, _autoincrement_pk, _excluded

    meta = MetaData()
    auto = Table("a", meta, Column("id", Integer, primary_key=True, autoincrement=True), Column("n", String(5)))
    identity = Table("i", meta, Column("id", Integer, Identity(), primary_key=True))
    natural = Table("n", meta, Column("id", Integer, primary_key=True))  # autoincrement="auto", como refleja SQLite
    insert = BulkOptions(table="a", operation="insert", exclude_autoincrement_pk=True)

    assert (_autoincrement_pk(auto), _autoincrement_pk(identity), _autoincrement_pk(natural)) == (["id"], ["id"], [])
    assert _excluded(auto, insert) == {"id"}
    assert _excluded(auto, BulkOptions(table="a", operation="update", exclude_autoincrement_pk=True)) == set()


def test_exclude_and_override_identity_are_incompatible(tmp_path: Path) -> None:
    import pandas as pd

    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview

    target, _ = _sqlite_target(tmp_path)
    options = BulkOptions(table="clientes", operation="insert", exclude_autoincrement_pk=True, override_identity=True)

    preview = build_bulk_preview(
        target, pd.DataFrame({"id": [7], "nombre": ["eva"]}), options,  # type: ignore[arg-type]
        outputs_dir=tmp_path / "p", work_dir=tmp_path / "w",
    )  # fmt: skip

    assert preview["sql_file"] is None
    assert preview["errors"] == [
        "«Que la BD asigne los ids» y «Conservar los valores de columnas identity» son incompatibles: elige una."
    ]


def test_preview_reports_the_autoincrement_pk_and_skips_matches_when_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La vista previa dice qué PK asigna la BD; excluida, no cuenta coincidencias. SQLite no la marca: se simula."""
    import pandas as pd

    from app.integrations.util_bbdd import bulk
    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview

    target, _ = _sqlite_target(tmp_path)  # clientes con id = 1
    monkeypatch.setattr(bulk, "_autoincrement_pk", lambda table: ["id"])
    monkeypatch.setattr("util_bbdd.bulk.preview.is_identity_pk", lambda column: True)
    frame = pd.DataFrame({"id": [1], "nombre": ["eva"]})

    def preview(exclude: bool) -> dict[str, object]:
        options = BulkOptions(table="clientes", operation="insert", exclude_autoincrement_pk=exclude)
        out = tmp_path / ("e" if exclude else "n")
        return build_bulk_preview(target, frame, options, outputs_dir=out / "p", work_dir=out / "w")  # type: ignore[arg-type]

    kept, excluded = preview(False), preview(True)

    assert (kept["autoincrement_pk"], kept["matches"]) == (["id"], 1)  # el id 1 ya existe
    assert (excluded["autoincrement_pk"], excluded["matches"], excluded["errors"]) == (["id"], None, [])


def test_identity_always_columns_of_the_mapped_frame() -> None:
    from sqlalchemy import Identity

    from app.integrations.util_bbdd.bulk import _identity_always

    table = Table(
        "t", MetaData(),
        Column("id", Integer, Identity(always=True), primary_key=True),
        Column("otro", Integer, Identity(always=False)),
        Column("nombre", String(10)),
    )  # fmt: skip

    assert _identity_always(table, ["id", "otro", "nombre"]) == ["id"]
    assert _identity_always(table, ["nombre"]) == []


@pytest.mark.parametrize("override", [False, True])
def test_identity_always_without_override_is_a_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, override: bool
) -> None:
    """util_bbdd rechaza en el modo seco las columnas GENERATED ALWAYS sin override_identity: error de validación."""
    import pandas as pd

    from app.integrations.util_bbdd import bulk
    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview

    target, _ = _sqlite_target(tmp_path)
    # SQLite no tiene columnas identity: se simula que «id» es GENERATED ALWAYS (PostgreSQL), tanto en la vista previa
    # de util_bbdd (7.1.0, G67) como en el aviso de la web.
    import dataclasses
    from typing import Any

    from util_bbdd.bulk import BulkCrud, BulkPreviewIssue

    original = BulkCrud.preview

    def preview_with_identity(self: Any, *args: Any, **kwargs: Any) -> Any:
        result = original(self, *args, **kwargs)
        if kwargs.get("override_identity"):
            return result
        issue = BulkPreviewIssue("BULK_PREVIEW_IDENTITY_ALWAYS", {"columns": ["id"]})
        return dataclasses.replace(result, issues=(*result.issues, issue))

    monkeypatch.setattr(BulkCrud, "preview", preview_with_identity)
    monkeypatch.setattr(bulk, "_identity_always", lambda table, columns: [c for c in ["id"] if c in set(columns)])
    frame = pd.DataFrame({"id": [7], "nombre": ["eva"]})
    options = BulkOptions(table="clientes", operation="insert", override_identity=override)

    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]

    if override:
        assert preview["errors"] == [] and preview["sql_file"] and preview["identity_always"] == ["id"]
    else:
        assert preview["sql_file"] is None
        assert preview["errors"] == [
            "Columnas GENERATED ALWAYS AS IDENTITY: id. Activa «Conservar los valores de columnas identity» o ponlas "
            "en «(no cargar)» para que las asigne la BD."
        ]


def test_sync_pk_results_are_json_ready_and_sanitized() -> None:
    from decimal import Decimal

    from app.integrations.util_bbdd.bulk import _sync_pk

    asked: list[list[str]] = []
    results = [
        SimpleNamespace(column_name="id", status="synced", max_value=Decimal("1000400"), error_msg=None),
        SimpleNamespace(column_name="id2", status="error", max_value=None,
                        error_msg="permission denied for sequence t_id_seq\nDETAIL: fila (1, 'secreto')"),
    ]  # fmt: skip
    crud = SimpleNamespace(sync_pk_sequences=lambda tables: asked.append(tables) or results)

    synced, failed = _sync_pk(crud, "s.t")

    assert asked == [["s.t"]]
    assert synced == {"column": "id", "status": "synced", "max_value": 1000400, "error": None}
    assert failed["status"] == "error" and "secreto" not in failed["error"]
    assert "permission denied" in failed["error"]


def test_bulk_message_warns_when_the_pk_counter_was_not_adjusted() -> None:
    from app.jobs.operations.bulk import result_message

    result = {**_result("insert", 2, 2, 0, 10, 12),
              "pk_sync": [{"column": "id", "status": "error", "max_value": None, "error": "permission denied"}]}  # fmt: skip

    assert result_message(result) == (
        "INSERT terminado: 2 filas insertadas; no se pudo ajustar el contador de la PK: permission denied"
    )


def test_insert_without_the_autoincrement_primary_key(tmp_path: Path) -> None:
    """Un insert sin la columna de la PK (la asigna la BD): vista previa y carga, sin contar coincidencias por PK."""
    import sqlite3

    import pandas as pd

    from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview, run_bulk
    from app.integrations.util_bbdd.catalog import build_params

    database = tmp_path / "destino.db"
    con = sqlite3.connect(database)
    con.execute("CREATE TABLE clientes (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT)")
    con.execute("INSERT INTO clientes (nombre) VALUES ('ana')")
    con.commit()
    con.close()
    target = Target("sqlite", build_params("sqlite", {"database": str(database)}), None)
    frame = pd.DataFrame({"nombre": ["eva", "luis"]})
    options = BulkOptions(table="clientes", operation="insert")

    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")
    result = run_bulk(target, frame, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o")

    assert preview["errors"] == [] and preview["matches"] is None
    assert (result["error"], result["matches"], result["target_rows_after"]) == (None, None, 3)
    assert result["pk_sync"] == []  # SQLite: util_bbdd no ajusta contadores
    con = sqlite3.connect(database)
    try:
        assert con.execute("SELECT id, nombre FROM clientes ORDER BY id").fetchall() == [
            (1, "ana"), (2, "eva"), (3, "luis"),
        ]  # fmt: skip
    finally:
        con.close()


@pytest.mark.parametrize("operation", ["insert", "update"])
def test_preview_sql_with_dates_as_text(tmp_path: Path, operation: str) -> None:
    """G48 (util_bbdd 5.2.0): las fechas de un CSV llegan como texto. Desde util_bbdd 9.5.0 van con el tipo de la columna."""
    import sqlite3

    from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview
    from app.integrations.util_bbdd.catalog import build_params

    database = tmp_path / "destino.db"
    con = sqlite3.connect(database)
    con.execute("CREATE TABLE eventos (id INTEGER PRIMARY KEY, alta DATETIME, dia DATE)")
    con.execute("INSERT INTO eventos VALUES (1, '2026-01-01 00:00:00', '2026-01-01')")
    con.commit()
    con.close()
    target = Target("sqlite", build_params("sqlite", {"database": str(database)}), None)
    csv = tmp_path / "eventos.csv"
    csv.write_text("id;alta;dia\n1;2026-10-18 20:45:24.000;2026-10-18\n", encoding="utf-8")
    frame = read_frame(csv, "csv", ReadOptions(), max_rows=10)
    assert isinstance(frame["alta"].iloc[0], str)  # pandas no convierte las fechas del CSV

    preview = build_bulk_preview(
        target, frame, BulkOptions(table="eventos", operation=operation),  # type: ignore[arg-type]
        outputs_dir=tmp_path / "p", work_dir=tmp_path / "w",
    )  # fmt: skip

    assert preview["errors"] == [] and preview["sql_file"] == f"sql/carga_{operation}.sql"
    sql = (tmp_path / "p" / preview["sql_file"]).read_text(encoding="utf-8")
    assert "'2026-10-18 20:45:24.000000'" in sql and "'2026-10-18'" in sql


@pytest.mark.parametrize(
    ("cancel_before", "committed", "message"),
    [
        (True, 0, "antes de escribir en el destino"),
        (False, 0, "la carga se deshizo entera"),
        (False, 4, "quedan confirmadas 4 filas de las particiones terminadas"),
    ],
)
def test_apply_job_ends_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel_before: bool, committed: int, message: str
) -> None:
    import json
    import logging
    from types import SimpleNamespace

    from app.domain.runs.operations import BulkPreviewParams
    from app.jobs.context import JobError
    from app.jobs.operations import bulk as job

    params = BulkPreviewParams.model_validate(
        {"upload": "01ARZ3NDEKTSV4RRFFQ69G5FAV", "target_connection": "destino", "table": "t", "operation": "insert"}
    )
    preview = {"operation": "insert", "rows": 6, "table": "t", "structure_hash": "h"}
    calls: list[dict[str, object]] = []
    result = {
        "operation": "insert", "rows": 6, "committed": committed, "target_rows_before": 0, "target_rows_after": committed,
        "cancelled": True, "error": None, "partitions": [], "rejected": 0, "verified": None,
    }  # fmt: skip
    monkeypatch.setattr(job, "_recheck", lambda ctx, p: (params, preview))
    monkeypatch.setattr(job, "_source", lambda ctx, p: (tmp_path / "f.csv", "csv", {}))
    monkeypatch.setattr(job, "_frames", lambda *a: None)
    monkeypatch.setattr(job, "run_bulk", lambda *a, **k: calls.append(k) or result)
    ctx = SimpleNamespace(
        params={"preview_run": "01ARZ3NDEKTSV4RRFFQ69G5FAV", "confirm": "destino"},
        run_dir=tmp_path,
        logger=logging.getLogger("test"),
        progress=lambda *a, **k: None,
        cancel_requested=lambda: cancel_before,
        connection_params=lambda alias: ("sqlite", {}),
    )

    with pytest.raises(JobError) as raised:
        job.run_apply(ctx)  # type: ignore[arg-type]

    assert raised.value.code == "cancelled" and message in raised.value.message.render("es")
    if cancel_before:
        assert calls == []
    else:
        assert calls[0]["progress"] is not None
        written = json.loads((tmp_path / "outputs" / "bulk" / "result.json").read_text(encoding="utf-8"))
        assert written["cancelled"] is True


def _indexed_table(*, unique: bool = False, schema: str | None = None) -> Table:
    from sqlalchemy import Index

    table = Table("t", MetaData(), Column("id", Integer, primary_key=True), Column("a", String), schema=schema)
    Index("ix_t_a", table.c.a, unique=unique)
    return table


def test_index_hints_by_engine() -> None:
    """W-15.2: aviso de lo que hará cada motor al desactivar índices; nada si no se pidió."""
    from app.integrations.util_bbdd.bulk import BulkOptions, index_hints

    def engine(name: str) -> SimpleNamespace:
        return SimpleNamespace(dialect=SimpleNamespace(name=name))

    on = BulkOptions(table="t", operation="insert", disable_indexes=True)
    table = _indexed_table()
    assert index_hints(engine("postgresql"), table, BulkOptions(table="t", operation="insert")) == []
    assert index_hints(engine("postgresql"), table, on) == [{"code": "indexes_postgresql", "params": {"indexes": 1}}]
    assert index_hints(engine("mssql"), table, on) == [{"code": "indexes_sqlserver", "params": {"indexes": 1}}]
    assert index_hints(engine("oracle"), table, on) == [{"code": "indexes_oracle", "params": {"indexes": 1}}]
    assert index_hints(engine("mysql"), table, on) == [{"code": "indexes_no_effect", "params": {"engine": "mysql"}}]
    # Los únicos no se desactivan: sin secundarios no únicos, la opción no cambia nada.
    assert index_hints(engine("postgresql"), _indexed_table(unique=True), on) == [
        {"code": "indexes_none", "params": {}}
    ]


def test_oracle_rebuild_script_only_for_oracle(tmp_path: Path) -> None:
    """W-15.2 (D16-8): en Oracle se escribe antes de cargar el ``ALTER INDEX … REBUILD`` de los índices afectados."""
    from sqlalchemy.dialects import oracle, postgresql

    from app.integrations.util_bbdd.bulk import REBUILD_FILE, _rebuild_script

    _rebuild_script(SimpleNamespace(dialect=postgresql.dialect()), _indexed_table(), tmp_path)
    assert not (tmp_path / REBUILD_FILE).exists()
    _rebuild_script(SimpleNamespace(dialect=oracle.dialect()), _indexed_table(unique=True), tmp_path)
    assert not (tmp_path / REBUILD_FILE).exists()

    _rebuild_script(SimpleNamespace(dialect=oracle.dialect()), _indexed_table(schema="app"), tmp_path)
    script = (tmp_path / REBUILD_FILE).read_text(encoding="utf-8")
    assert script.splitlines()[-1] == "ALTER INDEX app.ix_t_a REBUILD;"
    assert script.startswith("-- ")


def test_index_results_and_message() -> None:
    """W-15.2: el resultado por índice sale de ``last_maintenance_result``; un ``failed`` se dice en el mensaje."""
    from app.integrations.util_bbdd.bulk import _index_results
    from app.jobs.operations.bulk import result_message

    assert _index_results(SimpleNamespace(last_maintenance_result=None)) == []
    maintenance = SimpleNamespace(
        index_results=[
            SimpleNamespace(index_name="ix_a", action="recreated", error_msg=None),
            SimpleNamespace(index_name="ix_b", action="failed", error_msg="ORA-01652: unable to extend\n[SQL: x]"),
        ]
    )
    results = _index_results(SimpleNamespace(last_maintenance_result=maintenance))
    assert results[0] == {"index": "ix_a", "action": "recreated", "error": None}
    assert results[1]["action"] == "failed" and results[1]["error"].startswith("ORA-01652")
    assert "[SQL" not in results[1]["error"]

    result = {
        "operation": "insert", "rows": 2, "committed": 2, "rejected": 0, "verified": True,
        "target_rows_before": 0, "target_rows_after": 2, "pk_sync": [], "index_results": results,
    }  # fmt: skip
    assert result_message(result).endswith("; 1 índices sin reconstruir: revisa el resultado")


def test_stream_passes_disable_indexes() -> None:
    """W-15.2: el insert por bloques pide ``disable_indexes="secondary"`` solo con la opción."""
    from app.integrations.util_bbdd.bulk import BulkOptions, _stream

    calls: list[object] = []
    crud = SimpleNamespace(bulk_insert_from_chunks=lambda *a, **k: calls.append(k["disable_indexes"]))
    _stream(crud, BulkOptions(table="t", operation="insert"), iter([]), "t")
    _stream(crud, BulkOptions(table="t", operation="insert", disable_indexes=True), iter([]), "t")
    assert calls == [False, "secondary"]


@pytest.mark.parametrize(
    ("columns", "mapping"),
    [(["id", "nombre", "alias"], {"nombre": "nombre", "alias": "nombre"}), (["id", "nombre", "nombre"], {})],
    ids=["correspondencia", "cabecera repetida"],
)
def test_two_file_columns_into_the_same_table_column_are_an_error(
    tmp_path: Path, columns: list[str], mapping: dict[str, str]
) -> None:
    """Ganaba la última sin aviso."""
    import pandas as pd

    from app.integrations.util_bbdd.bulk import BulkOptions, build_bulk_preview

    target, _ = _sqlite_target(tmp_path)
    frame = pd.DataFrame([[2, "eva", "otra"]], columns=columns)
    options = BulkOptions(table="clientes", operation="insert", mapping=mapping)

    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")  # type: ignore[arg-type]

    assert sum("misma columna de la tabla: nombre" in error for error in preview["errors"]) == 1, preview["errors"]
    assert not any("BULK_PREVIEW" in error for error in preview["errors"]), preview["errors"]
