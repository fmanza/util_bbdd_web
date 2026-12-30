"""Piezas puras del motor de ejecuciones: ULID, workspace, ZIP, ``RunAuditSink`` y catálogo de operaciones."""

from __future__ import annotations

import io
import json
import sys
import threading
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath

import pytest
from util_bbdd.audit import AuditEvent, AuditSink

from app.core.ulid import ULID_PATTERN, new_ulid
from app.domain.runs.errors import RunParamsError, UnknownOperationError
from app.domain.runs.operations import get_operation, validate_params
from app.integrations.util_bbdd.audit_sink import RunAuditSink
from app.workspace.layout import (
    UnsafePathError,
    _without_extended_prefix,
    ensure_layout,
    run_relative_path,
    safe_path,
    scan_artifacts,
    write_json_atomic,
    zip_stream,
)

# --- ULID --------------------------------------------------------------------------------------------------------


def test_ulid_format_and_time_order() -> None:
    first = new_ulid(1_700_000_000_000)
    second = new_ulid(1_700_000_000_001)

    assert ULID_PATTERN.fullmatch(first) and len(first) == 26
    assert first < second
    assert len({new_ulid() for _ in range(1000)}) == 1000
    assert not ULID_PATTERN.fullmatch("../../etc/passwd")


# --- workspace ---------------------------------------------------------------------------------------------------


def test_run_relative_path_uses_only_ids() -> None:
    path = run_relative_path(3, 7, datetime(2026, 10, 20, 8, 5, 9, tzinfo=UTC), "noop", "01JABCDEFGHJKMNPQRSTVWXYZ0")

    assert path == "users/3/projects/7/runs/20261020-080509_noop_01JABCDEFGHJKMNPQRSTVWXYZ0"
    with pytest.raises(UnsafePathError):
        run_relative_path(3, 7, datetime.now(UTC), "../x", "01J")


@pytest.mark.parametrize("relative", ["../fuera.txt", "/etc/passwd", "a/../../b", "", "C:\\Windows\\win.ini", "."])
def test_safe_path_rejects_escapes(tmp_path: Path, relative: str) -> None:
    with pytest.raises(UnsafePathError):
        safe_path(tmp_path / "run", relative)


def test_safe_path_accepts_inside(tmp_path: Path) -> None:
    assert safe_path(tmp_path, "outputs/html/a.html") == (tmp_path / "outputs" / "html" / "a.html").resolve()


@pytest.mark.parametrize(
    ("resolved", "expected"),
    [
        ("\\\\?\\C:\\ws\\users\\1", "C:\\ws\\users\\1"),
        ("\\\\?\\UNC\\srv\\ws\\users\\1", "\\\\srv\\ws\\users\\1"),
        ("C:\\ws\\users\\1", "C:\\ws\\users\\1"),
    ],
)
def test_extended_prefix_is_removed(resolved: str, expected: str) -> None:
    assert PureWindowsPath(_without_extended_prefix(Path(resolved))) == PureWindowsPath(expected)


@pytest.mark.skipif(sys.platform != "win32", reason="La carrera es de ntpath.realpath (Windows)")
def test_safe_path_while_another_job_creates_the_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Otro job crea ``runs/`` entre las dos consultas de ``realpath``: el código de error cambia y queda el prefijo.
    import ntpath

    real = ntpath._getfinalpathname  # type: ignore[attr-defined, unused-ignore]
    parent = tmp_path / "users" / "1" / "projects" / "1" / "runs"

    def racing(path: str) -> str:
        try:
            return str(real(path))
        except OSError:
            parent.mkdir(parents=True, exist_ok=True)
            raise

    monkeypatch.setattr(ntpath, "_getfinalpathname", racing)

    assert safe_path(tmp_path, "users/1/projects/1/runs/r1") == parent / "r1"
    assert parent.is_dir()


def _sample_run(directory: Path) -> None:
    ensure_layout(directory)
    write_json_atomic(directory / "run.json", {"id": "x", "estado": "ok"})
    (directory / "logs" / "run.log").write_text('{"msg": "hola"}\n', encoding="utf-8")
    (directory / "outputs" / "html" / "a.html").write_text("<p>a</p>", encoding="utf-8")
    (directory / "outputs" / "graphs" / "g.svg").write_text("<svg/>", encoding="utf-8")
    (directory / "outputs" / "html" / ".tmp-x.json").write_text("{}", encoding="utf-8")
    (directory / "inputs" / "subida.csv").write_text("a,b", encoding="utf-8")


def test_scan_artifacts_classifies_and_hashes(tmp_path: Path) -> None:
    _sample_run(tmp_path)

    files = {f.path: f for f in scan_artifacts(tmp_path)}

    assert set(files) == {"run.json", "logs/run.log", "outputs/html/a.html", "outputs/graphs/g.svg"}
    assert files["run.json"].kind == "manifest"
    assert files["logs/run.log"].kind == "log"
    assert files["outputs/graphs/g.svg"].mime == "image/svg+xml"
    assert len(files["outputs/html/a.html"].sha256) == 64
    assert json.loads((tmp_path / "run.json").read_text(encoding="utf-8")) == {"id": "x", "estado": "ok"}


def test_zip_stream_contains_files_under_prefix(tmp_path: Path) -> None:
    _sample_run(tmp_path)

    data = b"".join(
        zip_stream(tmp_path, ["run.json", "outputs/html/a.html", "outputs/html/no-existe.html"], prefix="run-x")
    )

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert sorted(archive.namelist()) == ["run-x/outputs/html/a.html", "run-x/run.json"]
        assert archive.read("run-x/outputs/html/a.html") == b"<p>a</p>"


def test_zip_stream_rejects_traversal(tmp_path: Path) -> None:
    _sample_run(tmp_path)

    with pytest.raises(UnsafePathError):
        b"".join(zip_stream(tmp_path / "outputs", ["../run.json"], prefix="x"))


# --- RunAuditSink (contrato de util_bbdd.audit.AuditSink) ---------------------------------------------------------


def _event(n: int) -> AuditEvent:
    return AuditEvent.now(
        source="bulk", kind="operation", status="ok", engine="sqlite", target=f"t{n}", operation="INSERT", rows=n,
        message="Key (id)=(42) already exists",
    )  # fmt: skip


def test_run_audit_sink_follows_util_bbdd_contract(tmp_path: Path) -> None:
    log = tmp_path / "logs" / "run.log"
    sink = RunAuditSink(log)

    assert isinstance(sink, AuditSink)
    sink.write([])
    assert not log.exists()
    threads = [threading.Thread(target=sink.write, args=([_event(i), _event(i + 100)],)) for i in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    sink.close()
    sink.close()
    with pytest.raises(ValueError):
        sink.write([_event(1)])

    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 40
    assert all(line["logger"] == "util_bbdd.audit" and line["source"] == "bulk" for line in lines)
    assert all("message" not in line for line in lines)
    assert sink.counts["ok"] == 40


# --- catálogo de operaciones -------------------------------------------------------------------------------------


def test_noop_params_defaults_and_validation() -> None:
    spec = get_operation("noop")

    assert validate_params(spec, {}) == {"steps": 3, "step_seconds": 1.0, "fail": False, "connection": None}
    assert {p.name: p.type for p in spec.params} == {
        "steps": "integer",
        "step_seconds": "float",
        "fail": "boolean",
        "connection": "connection",
    }
    assert spec.connection_params({"connection": "origen"}) == ["origen"]
    with pytest.raises(RunParamsError) as info:
        validate_params(spec, {"steps": 99, "extra": 1})
    locs = {tuple(e["loc"]) for e in info.value.extra["errors"]}  # type: ignore[attr-defined]
    assert ("body", "params", "steps") in locs
    assert ("body", "params", "extra") in locs
    with pytest.raises(UnknownOperationError):
        get_operation("rm -rf")


@pytest.mark.parametrize(
    ("operation", "param", "switch"),
    [
        ("documentation", "tables_per_document", "word"),
        ("documentation", "html_items_per_page", "html"),
        ("compare", "indexes", "tables"),
        ("compare", "foreign_keys", "tables"),
        ("compare", "comments", "tables"),
        ("compare", "sql_dialect", "sql"),
    ],
)
def test_dependent_options_require_their_switch(operation: str, param: str, switch: str) -> None:
    """Opciones que solo aplican con otro interruptor: el formulario las oculta (y no las envía) sin él."""
    params = {p.name: p for p in get_operation(operation).params}
    assert params[param].requires == switch
    assert params[switch].type == "boolean"


def test_dependent_options_fall_back_to_defaults_when_omitted() -> None:
    """Sin las opciones ocultas, el servidor aplica sus valores por defecto."""
    params = validate_params(
        get_operation("compare"),
        {"source_connection": "a", "target_connection": "b", "tables": False, "views": True, "sql": False},
    )
    assert (params["indexes"], params["sql_dialect"]) == (True, "auto")


def test_run_log_hides_the_text_of_libraries() -> None:
    """Lo leen todos los miembros: sin el servidor de una conexión privada ni valores de filas."""
    import logging
    import sys

    from app.jobs.runner import RunLogFormatter

    try:
        raise ConnectionError("connection to server at db.privada.local failed")
    except ConnectionError:
        info = sys.exc_info()
    library = logging.LogRecord("util_bbdd.managers", logging.ERROR, "x.py", 1, "host=db.privada.local", (), info)
    own = logging.LogRecord("app.jobs.run", logging.INFO, "x.py", 1, "Ejecución iniciada", (), None)

    text = RunLogFormatter().format(library)

    assert "privada" not in text
    assert json.loads(text)["logger"] == "util_bbdd.managers" and json.loads(text)["exc_type"] == "ConnectionError"
    assert json.loads(RunLogFormatter().format(own))["msg"] == "Ejecución iniciada"
