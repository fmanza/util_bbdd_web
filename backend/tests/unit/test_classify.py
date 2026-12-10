"""``classify``: familia de util_bbdd (``category``, 7.1.0, G63) y respaldo por tipo para el resto."""

from __future__ import annotations

import pytest
from util_bbdd import exceptions as e

from app.integrations.util_bbdd.isolated import classify


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (e.DriverNotFoundError("sin driver"), "driver_missing"),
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
