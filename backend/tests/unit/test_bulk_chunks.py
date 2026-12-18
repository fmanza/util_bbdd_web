"""Ficheros grandes en la carga: lectura de CSV por bloques, vista previa con SQL de muestra y carga por bloques
(``bulk_*_from_chunks`` de util_bbdd) sobre SQLite real."""

from __future__ import annotations

import sqlite3
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.errors import AppError
from app.domain.uploads.errors import UploadContentError
from app.domain.uploads.files import ReadOptions, describe, iter_frames
from app.i18n import Msg
from app.integrations.util_bbdd import bulk
from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview, run_bulk
from app.integrations.util_bbdd.catalog import build_params
from app.integrations.util_bbdd.progress import RunProgress


def _text(exc: AppError) -> str:
    """Detalle y errores por campo en español (ADR-015: el error lleva un ``Msg``, no el texto)."""
    parts = [exc.detail.render("es")] if exc.detail else []
    parts += [e["msg"].render("es") for e in exc.extra.get("errors", []) if isinstance(e.get("msg"), Msg)]  # type: ignore[attr-defined]
    return " ".join(parts)


def _csv(tmp_path: Path, text: str, encoding: str = "utf-8") -> Path:
    path = tmp_path / "f.csv"
    path.write_bytes(text.encode(encoding))
    return path


def test_iter_frames_reads_a_csv_in_chunks_with_the_row_limit(tmp_path: Path) -> None:
    path = _csv(tmp_path, " id ;nombre\n" + "".join(f"{i};n{i}\n" for i in range(5)))

    chunks = list(iter_frames(path, "csv", ReadOptions(), max_rows=10, chunk_rows=2))

    assert [len(c) for c in chunks] == [2, 2, 1]
    assert all(list(c.columns) == ["id", "nombre"] for c in chunks)  # separador detectado y nombres limpios
    with pytest.raises(UploadContentError) as raised:
        list(iter_frames(path, "csv", ReadOptions(), max_rows=4, chunk_rows=2))
    assert "más de 4 filas" in _text(raised.value)


def test_iter_frames_of_a_header_only_csv_gives_one_empty_chunk(tmp_path: Path) -> None:
    (chunk,) = iter_frames(_csv(tmp_path, "id,nombre\n"), "csv", ReadOptions(), max_rows=10)

    assert list(chunk.columns) == ["id", "nombre"] and chunk.empty


def test_the_encoding_is_checked_on_the_whole_file_not_on_its_head(tmp_path: Path) -> None:
    """Un carácter de Windows-1252 más allá de lo que se mira para el separador: no es UTF-8."""
    path = _csv(tmp_path, "id,nombre\n" + "1,ana\n" * 20_000 + "2,Begoña\n", "cp1252")

    info = describe(path, "csv", ReadOptions())
    last = list(iter_frames(path, "csv", ReadOptions(), max_rows=100_000))[-1]

    assert (info["encoding"], info["delimiter"]) == ("cp1252", ",")
    assert last.iloc[-1]["nombre"] == "Begoña"
    with pytest.raises(UploadContentError) as raised:
        list(iter_frames(path, "csv", ReadOptions(encoding="utf-8"), max_rows=100_000))
    assert "no está en utf-8" in _text(raised.value)


def _target(tmp_path: Path) -> tuple[Target, Path]:
    database = tmp_path / "destino.db"
    con = sqlite3.connect(database)
    con.execute("CREATE TABLE clientes (id INTEGER PRIMARY KEY, nombre TEXT)")
    con.executemany("INSERT INTO clientes VALUES (?, ?)", [(1, "ana"), (2, "luis")])
    con.commit()
    con.close()
    return Target("sqlite", build_params("sqlite", {"database": str(database)}), None), database


def _rows(database: Path) -> list[tuple[object, ...]]:
    con = sqlite3.connect(database)
    try:
        return con.execute("SELECT id, nombre FROM clientes ORDER BY id").fetchall()
    finally:
        con.close()


def test_preview_counts_every_chunk_and_writes_a_sample_of_the_sql(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, database = _target(tmp_path)
    path = _csv(tmp_path, "id,nombre\n" + "".join(f"{i},n{i}\n" for i in (1, 2, 3, 4, 5)))
    frames = partial(iter_frames, path, "csv", ReadOptions(), max_rows=10, chunk_rows=2)
    monkeypatch.setattr(bulk, "SQL_SAMPLE_ROWS", 1)  # salen del primer bloque
    options = BulkOptions(table="clientes", operation="update")

    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")

    assert (preview["rows"], preview["matches"], preview["sql_sample_rows"]) == (5, 2, 1)  # 1 y 2 existen
    sql = (tmp_path / "p" / preview["sql_file"]).read_text(encoding="utf-8")
    assert sql.startswith("-- SQL de muestra: primeras 1 de 5 filas\n")
    assert sql.count("UPDATE") == 1
    assert len(preview["sample"]) == 2  # la muestra sale del primer bloque
    assert _rows(database) == [(1, "ana"), (2, "luis")]


def test_preview_of_a_small_file_has_the_whole_sql(tmp_path: Path) -> None:
    target, _ = _target(tmp_path)
    frames = partial(iter_frames, _csv(tmp_path, "id,nombre\n7,eva\n"), "csv", ReadOptions(), max_rows=10)

    preview = build_bulk_preview(
        target, frames, BulkOptions(table="clientes", operation="insert"),
        outputs_dir=tmp_path / "p", work_dir=tmp_path / "w",
    )  # fmt: skip

    assert preview["sql_sample_rows"] is None
    assert not (tmp_path / "p" / preview["sql_file"]).read_text(encoding="utf-8").startswith("--")


def test_chunked_insert_isolates_the_rejected_rows_in_one_transaction(tmp_path: Path) -> None:
    """Sin plan paralelo la carga va por ``bulk_insert_from_chunks``: los rechazos (``isolate``) funcionan igual."""
    target, database = _target(tmp_path)
    path = _csv(tmp_path, "id,nombre\n3,eva\n4,leo\n2,repetido\n5,max\n6,sol\n")
    frames = partial(iter_frames, path, "csv", ReadOptions(), max_rows=10, chunk_rows=2)
    options = BulkOptions(table="clientes", operation="insert", on_error="isolate", chunk_size=1)
    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")
    reported: list[tuple[str, int | None]] = []
    progress = RunProgress(lambda m, p: reported.append((m, p)), lambda: False, ["rows"], {"rows": "Filas"}, total=5)

    result = run_bulk(
        target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o",
        progress=progress,
    )  # fmt: skip

    # La carga INSERT no vuelve a contar las coincidencias (las contó la vista previa): ``matches`` None.
    assert (result["rows"], result["rejected"], result["error"], result["matches"]) == (5, 1, None, None)
    assert (result["target_rows_before"], result["target_rows_after"]) == (2, 6)
    assert _rows(database)[2:] == [(3, "eva"), (4, "leo"), (5, "max"), (6, "sol")]
    assert (tmp_path / "o" / "rejects" / "rechazos.csv").read_text(encoding="utf-8").count("repetido") == 1
    assert reported[-1][0].startswith("Filas: 5 de 5") and reported[-1][1] == 99


def test_chunked_delete_and_parallel_update(tmp_path: Path) -> None:
    """Borrado por bloques (``bulk_delete_from_chunks``) y actualización con «Paralelo» (en SQLite, un hilo)."""
    target, database = _target(tmp_path)
    path = _csv(tmp_path, "id,nombre\n1,ANA\n2,LUIS\n")
    frames = partial(iter_frames, path, "csv", ReadOptions(), max_rows=10, chunk_rows=1)

    def apply(options: BulkOptions) -> dict[str, object]:
        out = tmp_path / options.operation
        preview = build_bulk_preview(target, frames, options, outputs_dir=out / "p", work_dir=out / "w")
        return run_bulk(target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=out / "o")

    updated = apply(BulkOptions(table="clientes", operation="update", parallel=True))
    assert (updated["rows"], updated["error"], _rows(database)) == (2, None, [(1, "ANA"), (2, "LUIS")])

    deleted = apply(BulkOptions(table="clientes", operation="delete"))
    assert (deleted["rows"], deleted["matches"], deleted["verified"], _rows(database)) == (2, 2, True, [])


def test_only_update_and_delete_count_the_matches_again_when_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Al cargar, las coincidencias por PK se cuentan solo donde deciden (update/delete: ``MatchesChangedError`` y
    ``verify``); en un insert ya las contó la vista previa (medido el 2026-12-11: del 10 al 40 % de la carga)."""
    target, database = _target(tmp_path)
    frames = partial(iter_frames, _csv(tmp_path, "id,nombre\n3,eva\n4,leo\n"), "csv", ReadOptions(), max_rows=10)
    scans: list[str] = []
    real_scan = bulk._scan

    def scan(*args: object) -> tuple[int, int | None]:
        scans.append(args[2].operation)  # type: ignore[attr-defined]
        return real_scan(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(bulk, "_scan", scan)
    loaded: dict[str, tuple[list[str], object, object]] = {}
    for operation in ("insert", "update", "delete"):
        options = BulkOptions(table="clientes", operation=operation)  # type: ignore[arg-type]
        out = tmp_path / operation
        preview = build_bulk_preview(target, frames, options, outputs_dir=out / "p", work_dir=out / "w")
        scans.clear()
        result = run_bulk(
            target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=out / "o",
            expected_matches=preview["matches"],
        )  # fmt: skip
        loaded[operation] = (list(scans), result["matches"], result["verified"])

    assert loaded == {"insert": ([], None, True), "update": (["update"], 2, True), "delete": (["delete"], 2, True)}
    assert _rows(database) == [(1, "ana"), (2, "luis")]


def test_parallel_with_a_one_thread_plan_loads_by_chunks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """«Paralelo» con un plan de un hilo (SQLite; también con ``require_atomic``) carga por bloques: juntar el fichero
    solo gastaría memoria (medido el 2026-12-11: 2,3× el CSV, sin ganar tiempo)."""
    target, database = _target(tmp_path)
    path = _csv(tmp_path, "id,nombre\n3,eva\n4,leo\n5,max\n")
    frames = partial(iter_frames, path, "csv", ReadOptions(), max_rows=10, chunk_rows=1)
    options = BulkOptions(table="clientes", operation="insert", parallel=True)
    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")
    used: list[str] = []
    real_stream, real_call = bulk._stream, bulk._call

    def stream(*args: object, **kwargs: object) -> None:
        used.append("chunks")
        real_stream(*args, **kwargs)  # type: ignore[arg-type]

    def call(*args: object, **kwargs: object) -> None:
        used.append("whole")
        real_call(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(bulk, "_stream", stream)
    monkeypatch.setattr(bulk, "_call", call)
    result = run_bulk(
        target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o",
        expected_rows=preview["rows"],
    )  # fmt: skip

    assert preview["parallel"]["workers"] == 1 and used == ["chunks"]
    assert (result["rows"], result["error"], result["verified"]) == (3, None, True)
    assert [row[0] for row in _rows(database)] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("operation", ["insert", "update"])
def test_a_parallel_plan_joins_the_file_only_for_update_and_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """W-06 (util_bbdd 9.1.0): con varios hilos, el insert va por bloques (``bulk_insert_from_chunks(parallel=…)``) sin
    juntar el fichero; update y delete lo siguen juntando para repartir por PK en particiones disjuntas."""
    target, database = _target(tmp_path)
    text = "id,nombre\n3,eva\n4,leo\n5,max\n" if operation == "insert" else "id,nombre\n1,ANA\n2,LUIS\n"
    frames = partial(iter_frames, _csv(tmp_path, text), "csv", ReadOptions(), max_rows=10, chunk_rows=1)
    options = BulkOptions(table="clientes", operation=operation, parallel=True)  # type: ignore[arg-type]
    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "p", work_dir=tmp_path / "w")
    used: list[tuple[str, object]] = []
    real_stream, real_call = bulk._stream, bulk._call

    def stream(*args: object, **kwargs: object) -> None:
        used.append(("chunks", kwargs.get("parallel")))
        real_stream(*args, **kwargs)  # type: ignore[arg-type]

    def call(*args: object, **kwargs: object) -> None:
        used.append(("whole", None))
        real_call(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(bulk, "_whole", lambda *_: True)  # SQLite planifica un hilo: se fuerza el plan de varios
    monkeypatch.setattr(bulk, "_stream", stream)
    monkeypatch.setattr(bulk, "_call", call)
    result = run_bulk(
        target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "o",
        expected_rows=preview["rows"], expected_matches=preview["matches"],
    )  # fmt: skip

    assert result["error"] is None
    if operation == "insert":
        assert len(used) == 1 and used[0][0] == "chunks" and used[0][1] is not None
        assert [row[0] for row in _rows(database)] == [1, 2, 3, 4, 5]
    else:
        assert used == [("whole", None)]
        assert _rows(database) == [(1, "ANA"), (2, "LUIS")]


@pytest.mark.parametrize(
    ("parallel", "workers", "rows", "whole"),
    [(False, 4, 10, False), (True, 4, 10, True), (True, 1, 10, False), (True, 1, None, True)],
)
def test_only_a_plan_of_several_threads_joins_the_file(
    parallel: bool, workers: int, rows: int | None, whole: bool
) -> None:
    """Sin las filas de la vista previa no se sabe el plan: se junta, como antes, si se pidió «Paralelo»."""
    crud = SimpleNamespace(parallel_plan=lambda operation, n: SimpleNamespace(workers=workers))
    assert bulk._whole(crud, BulkOptions(table="t", operation="insert", parallel=parallel), rows) is whole


def test_run_progress_uses_the_known_total_when_util_bbdd_has_none() -> None:
    progress = RunProgress(lambda m, p: None, lambda: False, ["rows"], {"rows": "Filas"}, total=200)
    event = SimpleNamespace(phase="rows", current=50, total=None, fraction=None, message="clientes")

    assert (progress.message(event), progress.percent(event)) == ("Filas: 50 de 200 (clientes)", 25)
