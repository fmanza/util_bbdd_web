"""Destinos de un ``dsn`` de Oracle, leídos con el analizador del propio driver.

La allowlist tiene que comprobar los mismos hosts a los que conectará python-oracledb. Interpretar la cadena por nuestra
cuenta se queda atrás en cuanto el driver admite otra forma de escribirla.
"""

from __future__ import annotations

import re
from typing import Any, Final

_PROTOCOLS: Final = frozenset({"tcp", "tcps"})
#: Un nombre o una IP. Un ``HOST`` repetido en la misma dirección llega como el texto de una lista (``"['a', 'b']"``), y
#: cada cliente de Oracle se queda con uno distinto.
_HOST: Final = re.compile(r"[^\s'\"(){},]+")


class UnsupportedDsnError(ValueError):
    """El driver no entiende el ``dsn``, o usa un proxy o un protocolo que la web no admite."""


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [value]


def oracle_dsn_hosts(dsn: str) -> list[str]:
    """Todos los hosts de ``dsn`` (Easy Connect, descriptor o alias de ``tnsnames.ora``), sin repetir.

    Raises:
        UnsupportedDsnError: No se puede analizar, pasa por un proxy o no es TCP/TCPS.
    """
    import oracledb

    # Antes de analizarlo: con otros esquemas (``ldap://``, ``config-…://``) el driver iría a buscar la configuración.
    scheme, separator, _ = dsn.partition("(")[0].partition("://")
    if separator and scheme.strip().lower() not in _PROTOCOLS:
        raise UnsupportedDsnError("protocolo")
    params = oracledb.ConnectParams()
    try:
        params.parse_connect_string(dsn)
    except Exception as exc:  # cadena del usuario: el driver lanza sus errores y también los de Python
        raise UnsupportedDsnError("formato") from exc
    hosts = _as_list(params.host)
    if any(_as_list(params.https_proxy)):
        raise UnsupportedDsnError("proxy")
    if not hosts or not all(host and _HOST.fullmatch(str(host)) for host in hosts):
        raise UnsupportedDsnError("host")
    return list(dict.fromkeys(str(host) for host in hosts))
