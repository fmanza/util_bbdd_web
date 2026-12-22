"""Paso 0 (línea base) y puerta de salida: latencia de la ejecución aislada con ``spawn`` y con ``forkserver``.

Se ejecuta en la imagen ``backend-dev`` (Linux), un método por proceso (el servidor forkserver es único por proceso)::

    docker run --rm -v "<repo>/backend:/src/backend" -v "<esta carpeta>:/medir:ro" -w /src/backend \\
        util_bbdd_web:backend-dev uv run --frozen python /medir/medir_isolated.py spawn 6

Cada llamada es ``probe.test_task`` contra SQLite en memoria (importa util_bbdd, abre, ``ping()``, versión, cierra) a
través de ``isolated._child``, como ``run_isolated``. Se mide desde ``Process.start()`` hasta recibir la respuesta. Con
``N`` grande (200) y ``fugas`` se anota además el RSS del padre y del servidor forkserver y los zombis.

Modos: ``spawn`` (hoy), ``forkserver`` (sin precarga), ``forkserver+precarga`` (``probe``, ``metadata`` y ``sql`` de
``app.integrations.util_bbdd``) y ``forkserver+precarga+util_bbdd`` (además, ``util_bbdd``). Con ``actual-forkserver`` o ``actual-spawn`` se mide ``run_isolated`` tal cual, tras ``isolated.configure`` (como
hace la API al arrancar; puerta de salida).
"""

from __future__ import annotations

import multiprocessing as mp
import os
import statistics
import sys
import time

sys.path.insert(0, "/src/backend")

PRELOAD = [
    "app.integrations.util_bbdd.probe",
    "app.integrations.util_bbdd.metadata",
    "app.integrations.util_bbdd.sql",
]
TARGET = "app.integrations.util_bbdd.probe:test_task"
KWARGS = {"db_type": "sqlite", "conn_params": {"database": ":memory:"}}


def _rss_mb(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/status") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        return -1
    return -1


def _zombies() -> int:
    count = 0
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/stat") as handle:
                    if handle.read().split(")")[-1].split()[0] == "Z":
                        count += 1
            except OSError:
                pass
    return count


def _forkserver_pid() -> int | None:
    from multiprocessing import forkserver

    return getattr(forkserver._forkserver, "_forkserver_pid", None)


def one_call(ctx: mp.context.BaseContext) -> tuple[float, bool]:
    from app.integrations.util_bbdd.isolated import _child

    receive, send = ctx.Pipe(duplex=False)
    process = ctx.Process(target=_child, args=(send, TARGET, KWARGS), daemon=True)  # type: ignore[attr-defined]
    start = time.monotonic()
    process.start()
    send.close()
    if not receive.poll(120):
        raise SystemExit("sin respuesta del hijo")
    payload = receive.recv()
    elapsed = time.monotonic() - start
    receive.close()
    process.join(5)
    return elapsed, bool(payload.get("ok"))


def one_actual() -> tuple[float, bool]:
    from app.integrations.util_bbdd.isolated import run_isolated

    start = time.monotonic()
    result = run_isolated(TARGET, KWARGS, timeout=120)
    return time.monotonic() - start, result.ok


def main() -> None:
    mode = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    leaks = len(sys.argv) > 3 and sys.argv[3] == "fugas"
    ctx = None
    if mode.startswith("actual-"):
        from app.integrations.util_bbdd.isolated import configure

        print(f"configure -> {configure(mode.removeprefix('actual-'))}")
    else:
        ctx = mp.get_context(mode.split("+")[0])
        if "+precarga" in mode:
            # +util_bbdd: también la librería (probe, metadata y sql solo la importan dentro de cada tarea)
            ctx.set_forkserver_preload(PRELOAD + (["util_bbdd"] if mode.endswith("+util_bbdd") else []))
    times: list[float] = []
    failures = 0
    for i in range(n):
        elapsed, ok = one_actual() if ctx is None else one_call(ctx)
        times.append(elapsed)
        failures += not ok
        if leaks and (i == 0 or (i + 1) % 50 == 0):
            server = _forkserver_pid()
            print(
                f"  tras {i + 1:3d}: padre {_rss_mb(os.getpid())} MB, "
                f"servidor {_rss_mb(server) if server else '-'} MB, zombis {_zombies()}"
            )
    rest = times[1:] or times
    print(
        f"{mode:22s} n={n} primero {times[0]:.2f}s  mediana(resto) {statistics.median(rest):.3f}s  "
        f"p90 {sorted(rest)[int(len(rest) * 0.9) - 1 if len(rest) > 1 else 0]:.3f}s  fallos {failures}"
    )


if __name__ == "__main__":
    main()
