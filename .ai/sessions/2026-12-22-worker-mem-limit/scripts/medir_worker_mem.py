"""Medición del pico de memoria del worker por escenario (sesión 2026-12-22-worker-mem-limit).

Uso (desde la raíz del repositorio, con el proyecto Compose ``ubw_mem`` levantado; la contraseña del admin de medición
por la entrada estándar; la del banco en ``UTIL_BBDD_BENCH_PASSWORD``, nunca se imprime)::

    backend/.venv/Scripts/python .ai/sessions/2026-12-22-worker-mem-limit/scripts/medir_worker_mem.py setup < pw.txt
    backend/.venv/Scripts/python .ai/sessions/2026-12-22-worker-mem-limit/scripts/medir_worker_mem.py run E-0 E-1 < pw.txt

``setup`` crea el proyecto, las conexiones y las subidas y guarda los ids en ``build/mem/state.json``. ``run`` ejecuta
cada escenario: reinicia el worker (cgroup nuevo: ``memory.peak`` a cero), espera a la precarga del forkserver, arranca
``muestreo.py`` dentro del contenedor, lanza las ejecuciones por la API, espera a que terminen y lee ``memory.peak`` y
``memory.events``. Muestras en ``build/logs/worker_mem_<escenario>.jsonl``; una línea por escenario en
``build/logs/worker_mem_resumen.txt``.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2 as httpx

BASE = os.environ.get("MEM_BASE", "http://127.0.0.1:8095")
COMPOSE = ["docker", "compose", "-p", "ubw_mem", "-f", "docker-compose.yml", "-f", "build/mem/compose.mem.yml",
           "--env-file", "build/mem/.env"]  # fmt: skip
WORKER = "ubw_mem-worker-1"
STATE = Path("build/mem/state.json")
DATA = Path("build/mem/datos")
LOGS = Path("build/logs")
SCRIPTS = Path(__file__).parent
TERMINAL = {"succeeded", "failed", "cancelled"}
MB = 2**20

SQLITE = {
    "e500": "esquema_500.db", "e500v2": "esquema_500_v2.db", "e2000": "esquema_2000.db",
    "vorigen": "volcado_origen.db", "vdestino": "volcado_destino.db", "carga": "carga.db",
}  # fmt: skip
UPLOADS = ("m1.csv", "m1.csv.gz", "m1.parquet", "m1.xlsx", "tope.xlsx")
CARGA_DDL = (
    "CREATE TABLE {t} (id INTEGER PRIMARY KEY, nombre VARCHAR(40), ciudad VARCHAR(40), importe NUMERIC(12,2), "
    "fecha VARCHAR(10), activo INTEGER, codigo VARCHAR(12), nota TEXT)"
)
CARGA_TABLES = ("carga_csv", "carga_gz", "carga_parquet", "carga_xlsx", "carga_tope", "carga_c2a", "carga_c2b")


# --- API ---------------------------------------------------------------------------------------------------------


def keep_cookies(client: httpx.Client, response: httpx.Response) -> None:
    """Cookies en ``Cookie`` a mano: las ``Secure`` (``__Host-``) no se reenvían por HTTP (como ``load_test.py``)."""
    jar = dict(item.split("=", 1) for item in client.headers.get("Cookie", "").split("; ") if "=" in item)
    jar.update(response.cookies.items())
    client.headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())


def login(password: str) -> httpx.Client:
    client = httpx.Client(base_url=BASE, timeout=600)
    first = client.get("/api/v1/auth/csrf")
    keep_cookies(client, first)
    r = client.post("/api/v1/auth/login", json={"username": "mem-admin", "password": password},
                    headers={"X-CSRF-Token": first.json()["csrf_token"]})  # fmt: skip
    r.raise_for_status()
    keep_cookies(client, r)
    client.headers["X-CSRF-Token"] = next(v for k, v in r.cookies.items() if k.endswith("ubw_csrf"))
    return client


def check(r: httpx.Response) -> Any:
    if r.status_code >= 400:
        raise SystemExit(f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:800]}")
    return r.json() if r.content else None


def launch(c: httpx.Client, state: dict[str, Any], op: str, params: dict[str, Any]) -> str:
    return check(c.post(f"/api/v1/projects/{state['project']}/runs", json={"operation": op, "params": params}))["id"]


def wait(c: httpx.Client, run_id: str) -> dict[str, Any]:
    while True:
        run = check(c.get(f"/api/v1/runs/{run_id}"))
        if run["status"] in TERMINAL:
            return run
        time.sleep(1)


def run_and_wait(c: httpx.Client, state: dict[str, Any], op: str, params: dict[str, Any]) -> dict[str, Any]:
    return wait(c, launch(c, state, op, params))


def brief(run: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "operation", "status", "error_code", "error_message", "duration_seconds")
    return {k: run.get(k) for k in keys}


# --- docker --------------------------------------------------------------------------------------------------------


def sh(*args: str, check_rc: bool = True) -> str:
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check_rc and p.returncode:
        raise SystemExit(f"{' '.join(args[:6])}…: {p.stderr[-800:]}")
    return p.stdout


def cg(name: str) -> str:
    return sh("docker", "exec", WORKER, "cat", f"/sys/fs/cgroup/{name}", check_rc=False)


def restart_worker(env: dict[str, str] | None = None) -> None:
    since = time.time()
    if env:  # recrea el contenedor con otra concurrencia o tope
        subprocess.run([*COMPOSE, "up", "-d", "--no-deps", "--force-recreate", "worker"], check=True,
                       env={**os.environ, **env}, capture_output=True)  # fmt: skip
    else:
        sh(*COMPOSE, "restart", "worker")
    for _ in range(120):
        p = subprocess.run(["docker", "logs", "--since", str(int(since) - 1), WORKER], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")  # fmt: skip
        logs = p.stdout + p.stderr  # el worker escribe el log en stderr
        if "Worker iniciado" in logs:
            time.sleep(8)  # precarga del forkserver (~3 s) en segundo plano
            return
        time.sleep(1)
    raise SystemExit("El worker no arrancó")


# --- preparación ---------------------------------------------------------------------------------------------------


def prepare_files() -> None:
    carga = DATA / "carga.db"
    carga.unlink(missing_ok=True)
    db = sqlite3.connect(carga)
    for t in CARGA_TABLES:
        db.execute(CARGA_DDL.format(t=t))
    db.commit()
    db.close()
    sh("docker", "exec", "ubw_mem-web-1", "mkdir", "-p", "/data/files/mem")
    for name in SQLITE.values():
        sh("docker", "cp", str(DATA / name), f"ubw_mem-web-1:/data/files/mem/{name}")
        # docker cp deja el fichero de root: copiarlo como el usuario de la app para que SQLite pueda escribirlo
        sh("docker", "exec", "ubw_mem-web-1", "sh", "-c", f"cd /data/files/mem && cp {name} {name}.tmp && rm -f {name} "
           f"&& mv {name}.tmp {name}")  # fmt: skip


def pg_prepare() -> None:
    """Schema ``ubw_mem`` en el PostgreSQL del banco: tablas del volcado y de la carga paralela."""
    import psycopg

    pw = os.environ["UTIL_BBDD_BENCH_PASSWORD"]
    with psycopg.connect(host="127.0.0.1", port=55432, user="bench", password=pw, dbname="bench",
                         autocommit=True) as conn:  # fmt: skip
        conn.execute("DROP SCHEMA IF EXISTS ubw_mem CASCADE")
        for stmt in (DATA / "volcado_pg.sql").read_text().split(";\n"):
            if stmt.strip():
                conn.execute(stmt)
        conn.execute(CARGA_DDL.format(t="ubw_mem.carga_par"))


def setup(c: httpx.Client) -> None:
    prepare_files()
    pg_prepare()
    r = c.post("/api/v1/admin/allowlist", json={"pattern": "host.docker.internal", "description": "medición"})
    if r.status_code not in (200, 201, 409):
        check(r)
    state: dict[str, Any] = {"project": check(c.post("/api/v1/projects", json={"name": f"mem-{int(time.time())}",
                                                                               "description": ""}))["id"]}  # fmt: skip
    conns = {k: {"db_type": "sqlite", "params": {"database": f"mem/{v}"}} for k, v in SQLITE.items()}
    conns["pg"] = {"db_type": "postgresql", "params": {"host": "host.docker.internal", "port": 55432,
                                                       "database": "bench", "user": "bench"},
                   "password": os.environ["UTIL_BBDD_BENCH_PASSWORD"]}  # fmt: skip
    for alias, body in conns.items():
        conn = check(c.post("/api/v1/connections", json={"name": f"mem-{alias}-{state['project']}", "read_only": False,
                                                          **body}))  # fmt: skip
        check(c.post(f"/api/v1/projects/{state['project']}/connections", json={"connection_id": conn["id"],
                                                                                "alias": alias}))  # fmt: skip
    state["uploads"] = {}
    for name in UPLOADS:
        path = DATA / name
        with path.open("rb") as f:
            up = check(c.post(f"/api/v1/projects/{state['project']}/uploads", files={"file": (name, f)}))
        state["uploads"][name] = up["id"]
        print(f"subido {name}: {path.stat().st_size / MB:.1f} MB")
    STATE.write_text(json.dumps(state, indent=2))
    print(json.dumps(state))


# --- escenarios ----------------------------------------------------------------------------------------------------


def bulk(c: httpx.Client, st: dict[str, Any], upload: str, conn: str, table: str, op: str = "insert",
         parallel: bool = False, schema: str | None = None) -> list[dict[str, Any]]:  # fmt: skip
    params: dict[str, Any] = {"upload": st["uploads"][upload], "target_connection": conn, "table": table,
                              "operation": op, "parallel": parallel}  # fmt: skip
    if schema:
        params["target_schema"] = schema
    preview = run_and_wait(c, st, "bulk_preview", params)
    out = [brief(preview)]
    if preview["status"] != "succeeded":
        return out
    pv = check(c.get(f"/api/v1/runs/{preview['id']}/bulk-preview"))
    out[0]["plan"] = {k: pv.get(k) for k in ("rows", "matches", "parallel", "memory_warning")}
    apply: dict[str, Any] = {"preview_run": preview["id"], "confirm": conn, "accept_non_atomic": parallel}
    if op != "insert":
        apply["confirm_rows"] = pv.get("matches")
    out.append(brief(run_and_wait(c, st, "bulk_apply", apply)))
    return out


def dump(c: httpx.Client, st: dict[str, Any], src: str, dst: str, dst_schema: str | None = None,
         **opts: Any) -> list[dict[str, Any]]:  # fmt: skip
    params = {"source_connection": src, "target_connection": dst, "truncate_target": True, **opts}
    if dst_schema:
        params["target_schema"] = dst_schema
    preview = run_and_wait(c, st, "dump_preview", params)
    out = [brief(preview)]
    if preview["status"] == "succeeded":
        out.append(brief(run_and_wait(c, st, "dump_apply", {"preview_run": preview["id"], "confirm": dst,
                                                            "confirm_truncate": "VACIAR"})))  # fmt: skip
    return out


def concurrent(c: httpx.Client, st: dict[str, Any], jobs: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    ids = [launch(c, st, op, params) for op, params in jobs]
    return [brief(wait(c, i)) for i in ids]


def preview_pair(c: httpx.Client, st: dict[str, Any], specs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Dos vistas previas de carga a la vez. Dos cargas no pueden escribir a la vez en la misma conexión
    (``runs.write_in_progress``); la vista previa lee el fichero entero igual que la carga (mismo pico en E-4b)."""
    return concurrent(c, st, [("bulk_preview", {"upload": st["uploads"][upload], "target_connection": "carga",
                                                "table": table, "operation": "insert"}) for upload, table in specs])


SCENARIOS: dict[str, Callable[[httpx.Client, dict[str, Any]], list[dict[str, Any]]]] = {
    "E-0": lambda c, st: [brief(run_and_wait(c, st, "noop", {"steps": 1, "step_seconds": 0}))],
    "E-1": lambda c, st: bulk(c, st, "m1.csv", "carga", "carga_csv"),
    "E-2": lambda c, st: bulk(c, st, "m1.csv.gz", "carga", "carga_gz"),
    "E-3": lambda c, st: bulk(c, st, "m1.parquet", "carga", "carga_parquet"),
    "E-4": lambda c, st: bulk(c, st, "m1.xlsx", "carga", "carga_xlsx"),
    "E-4b": lambda c, st: bulk(c, st, "tope.xlsx", "carga", "carga_tope"),
    "E-5": lambda c, st: bulk(c, st, "m1.csv", "pg", "carga_par", parallel=True, schema="ubw_mem"),
    "E-6": lambda c, st: bulk(c, st, "m1.csv", "pg", "carga_par", op="update", parallel=True, schema="ubw_mem"),
    "E-7": lambda c, st: [brief(run_and_wait(c, st, "documentation", {"connection": "e500"}))],
    "E-8": lambda c, st: [brief(run_and_wait(c, st, "documentation", {"connection": "e2000"}))],
    "E-9": lambda c, st: [brief(run_and_wait(c, st, "relationship_graph", {"connection": "e500"})),
                          brief(run_and_wait(c, st, "relationship_graph", {"connection": "e2000"}))],
    "E-10": lambda c, st: [brief(run_and_wait(c, st, "compare", {"source_connection": "e500",
                                                                 "target_connection": "e500v2"}))],
    "E-10b": lambda c, st: [brief(run_and_wait(c, st, "migrate_plan", {"source_connection": "pg", "source_schema":
                                                                       "ubw_mem", "target_engine": "mariadb"}))],
    "E-11": lambda c, st: dump(c, st, "vorigen", "vdestino"),
    "E-12": lambda c, st: dump(c, st, "vorigen", "vdestino", chunk_size=100_000, max_parallel_tables=4),
    "E-12b": lambda c, st: dump(c, st, "vorigen", "pg", dst_schema="ubw_mem", chunk_size=100_000,
                                max_parallel_tables=4),
    # E-13 (concurrencia 2) y las validaciones se componen con --env y estos escenarios dobles:
    "C-xlsx2": lambda c, st: preview_pair(c, st, [("tope.xlsx", "carga_c2a"), ("m1.xlsx", "carga_c2b")]),
    "C-doc2": lambda c, st: concurrent(c, st, [("documentation", {"connection": "e2000"}),
                                               ("documentation", {"connection": "e500"})]),
    "C-tope2": lambda c, st: preview_pair(c, st, [("tope.xlsx", "carga_c2a"), ("tope.xlsx", "carga_c2b")]),
    # V-2: un job que pasa del tope junto a otro pequeño (el pequeño debe terminar bien)
    "C-oom": lambda c, st: concurrent(c, st, [("noop", {"steps": 20, "step_seconds": 2}),
                                              ("bulk_preview", {"upload": st["uploads"]["tope.xlsx"],
                                                                "target_connection": "carga", "table": "carga_tope",
                                                                "operation": "insert"})]),
    "C-mix": lambda c, st: concurrent(c, st, [("documentation", {"connection": "e2000"}),
                                              ("noop", {"steps": 20, "step_seconds": 3})]),
}


def measure(c: httpx.Client, st: dict[str, Any], name: str, tag: str, env: dict[str, str] | None) -> None:
    restart_worker(env)
    peak_after_restart = int(cg("memory.peak") or 0)
    label = f"{name}{tag}"
    samples = (LOGS / f"worker_mem_{label}.jsonl").open("w")
    sampler = subprocess.Popen(["docker", "exec", "-i", WORKER, "python", "-u", "-"],
                               stdin=(SCRIPTS / "muestreo.py").open("rb"), stdout=samples)  # fmt: skip
    time.sleep(3)
    base = int(cg("memory.current") or 0)
    restarts = sh("docker", "inspect", "-f", "{{.RestartCount}}", WORKER).strip()
    started = time.time()
    runs = SCENARIOS[name](c, st)
    elapsed = time.time() - started
    time.sleep(1)
    sh("docker", "exec", WORKER, "touch", "/tmp/mem_stop", check_rc=False)
    try:
        sampler.wait(30)
    except subprocess.TimeoutExpired:
        sampler.kill()
    samples.close()
    peak = int(cg("memory.peak") or 0)
    events = dict(line.split() for line in cg("memory.events").splitlines() if line.strip())
    summary: dict[str, Any] = {}
    for line in (LOGS / f"worker_mem_{label}.jsonl").read_text().splitlines():
        if line.startswith('{"resumen"'):
            summary = json.loads(line)["resumen"]
    procs = summary.get("procs", {})
    by_role: dict[str, int] = {}
    for p in procs.values():
        by_role[p["role"]] = max(by_role.get(p["role"], 0), p["hwm"])
    row = {
        "escenario": label, "env": env or {}, "segundos": round(elapsed, 1),
        "peak_tras_reinicio_mb": round(peak_after_restart / MB), "base_mb": round(base / MB),
        "memory_peak_mb": round(peak / MB), "anon_max_mb": round(summary.get("peaks", {}).get("anon", 0) / MB),
        "current_max_mb": round(summary.get("peaks", {}).get("current", 0) / MB),
        "hwm_por_papel_mb": {k: round(v / MB) for k, v in by_role.items()},
        "jobs_hwm_mb": sorted((round(p["hwm"] / MB) for p in procs.values() if p["role"] == "job"), reverse=True),
        "oom_kill": int(events.get("oom_kill", 0)), "oom": int(events.get("oom", 0)),
        "reinicios": f"{restarts}->{sh('docker', 'inspect', '-f', '{{.RestartCount}}', WORKER).strip()}",
        "runs": runs,
    }
    with (LOGS / "worker_mem_resumen.txt").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False))


def main() -> None:
    password = sys.stdin.readline().strip()
    c = login(password)
    if sys.argv[1] == "setup":
        setup(c)
        return
    st = json.loads(STATE.read_text())
    args = sys.argv[2:]
    env: dict[str, str] | None = None
    tag = ""
    if args and args[0].startswith("--env="):  # --env=MEM_CONCURRENCY=2,MEM_WORKER_LIMIT=4g
        env = dict(kv.split("=", 1) for kv in args.pop(0)[6:].split(","))
        tag = "@" + "_".join(f"{v}" for v in env.values())
    for name in args:
        measure(c, st, name, tag, env)


if __name__ == "__main__":
    main()
