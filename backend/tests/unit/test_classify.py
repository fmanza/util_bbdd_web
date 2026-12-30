"""``classify``: familia de util_bbdd (``category``, 7.1.0, G63) y respaldo por tipo para el resto."""

from __future__ import annotations

import pytest
from util_bbdd import exceptions as e

from app.domain.connections.service import ERROR_MESSAGES
from app.i18n import LANGUAGES
from app.integrations.util_bbdd.isolated import TaskError, TaskResult, classify
from app.integrations.util_bbdd.probe import _error
from app.jobs.operations.documentation import library_msg


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (e.DriverNotFoundError("sin driver"), "driver_missing"),
        (e.ConnectionError("DPI-1047", code="ORACLE_CLIENT_INIT_FAILED"), "oracle_client_failed"),
        (e.PoolOpeningError("DPI-1047", code="ORACLE_CLIENT_INIT_FAILED"), "oracle_client_failed"),
        (e.QueryTimeoutError("lenta"), "timeout"),
        (e.PoolTimeoutError(), "timeout"),
        (e.InvalidArgumentError("mal"), "invalid_config"),
        (e.DocumentationConfigError("mal"), "invalid_config"),
        (e.PoolConnectionError("no"), "connection_failed"),
        (e.DatabaseConfigurationError("no"), "connection_failed"),
        (e.AuditExportError("disco"), "connection_failed"),  # other + OSError: respaldo por tipo, como antes
        (e.GraphvizRenderError("dot"), "unknown"),
        (e.DatabaseOperationError("fallo"), "unknown"),
        (ModuleNotFoundError("x"), "driver_missing"),
        (TimeoutError(), "timeout"),
        (KeyError("k"), "invalid_config"),
        (ConnectionRefusedError(), "connection_failed"),
        (RuntimeError("?"), "unknown"),
    ],
)
def test_classify(exc: BaseException, code: str) -> None:
    assert classify(exc) == code


def test_oracle_client_failure_has_its_own_message_in_tests_and_runs() -> None:
    """El motivo que ve el usuario cita el Instant Client y ``libaio``, no un servidor inaccesible."""
    exc = e.ConnectionError("DPI-1047 /ruta/interna", code="ORACLE_CLIENT_INIT_FAILED")
    result = TaskResult(None, TaskError(classify(exc), "ConnectionError"), 1)
    probe_error = _error(result)
    assert probe_error is not None and probe_error.code == "oracle_client_failed"

    for msg in (ERROR_MESSAGES[probe_error.code], library_msg(classify(exc), exc)):
        for lang in LANGUAGES:
            text = msg.render(lang)
            assert "libaio" in text and "Instant Client" in text
            assert "/ruta/interna" not in text
