"""Tareas de prueba para ``run_isolated`` (``tests/unit/test_isolated_start_method.py``): importables por el hijo."""

from __future__ import annotations

import os
import sys
import time

from app.i18n import Msg
from app.integrations.util_bbdd.isolated import PublicError

#: Lo que ``preloaded`` mira en el hijo, en el orden de ``ISOLATED_PRELOAD``.
PRELOADED_AT_IMPORT = "util_bbdd" in sys.modules


def preloaded() -> bool:
    """Si util_bbdd ya estaba importada cuando el hijo cargó este módulo (la trajo el servidor ``forkserver``)."""
    return PRELOADED_AT_IMPORT


def public_error() -> None:
    raise PublicError("invalid_config", Msg("connections.probe.invalid_config"))


def sleep(seconds: float) -> None:
    time.sleep(seconds)


def die() -> None:
    os._exit(3)
