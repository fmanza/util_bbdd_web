"""Variantes de la imagen: se detecta lo que hay en el servidor, sin conectar ni importar drivers."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core import image_variants as iv


def _variant(name: str, files_dir: Path, client_dir: str = "") -> iv.Variant:
    return next(v for v in iv.image_variants(files_dir, client_dir) if v.name == name)


def test_oracle_thick_needs_libaio_and_the_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = tmp_path / "instantclient_19_32"
    client.mkdir()
    (client / "libclntsh.so").write_bytes(b"x" * iv.MIN_LIBRARY_BYTES)

    monkeypatch.setattr(iv, "_loads", lambda _name: False)  # la imagen base: el fallo que se veía como conexión
    assert _variant("oracle_thick", tmp_path).status == "absent"
    assert _variant("oracle_thick", tmp_path, client.name).status == "incomplete"

    monkeypatch.setattr(iv, "_loads", lambda _name: True)
    assert _variant("oracle_thick", tmp_path, client.name).status == "ready"

    (client / "libclntsh.so").write_text("libclntsh.so.19.1", encoding="utf-8")  # enlace copiado como texto
    assert _variant("oracle_thick", tmp_path, client.name).status == "incomplete"


def test_odbc_driver_is_read_from_odbcinst(tmp_path: Path) -> None:
    ini = tmp_path / "odbcinst.ini"
    assert iv._has_sqlserver_odbc_driver(ini) is False
    ini.write_text("[PostgreSQL Unicode]\nDriver=x\n", encoding="utf-8")
    assert iv._has_sqlserver_odbc_driver(ini) is False
    ini.write_text("[ODBC Driver 18 for SQL Server]\nDriver=/opt/x%y.so\n", encoding="utf-8")
    assert iv._has_sqlserver_odbc_driver(ini) is True
    ini.write_text("sin sección", encoding="utf-8")
    assert iv._has_sqlserver_odbc_driver(ini) is False


def test_a_library_that_does_not_exist_does_not_load() -> None:
    assert iv._loads("libno_existe_ubw.so.1") is False
