"""Muestreo de memoria dentro del contenedor worker (sesión 2026-12-22-worker-mem-limit).

Se ejecuta con ``docker exec -i <worker> python -u - < muestreo.py`` y termina cuando existe ``/tmp/mem_stop``.
Cada 0,2 s lee del cgroup ``memory.current`` y ``memory.stat`` (anon, file, shmem); de cada proceso, ``VmHWM`` (pico
de RSS, monótono) y ``VmRSS``. Al terminar imprime una línea JSON ``{"resumen": …}`` con el máximo de cada valor del
cgroup y, por proceso, su papel (worker, forkserver, job, dot, otro), ``VmHWM`` máximo y la duración vista.
"""

import json
import os
import time

CG = "/sys/fs/cgroup"
STOP = "/tmp/mem_stop"


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def stat():
    out = {}
    for line in read(f"{CG}/memory.stat").splitlines():
        key, _, value = line.partition(" ")
        if key in ("anon", "file", "shmem"):
            out[key] = int(value)
    return out


def procs():
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        status = read(f"/proc/{pid}/status")
        if not status:
            continue
        fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
        hwm = int(fields.get("VmHWM", "0 kB").split()[0]) * 1024
        rss = int(fields.get("VmRSS", "0 kB").split()[0]) * 1024
        cmd = read(f"/proc/{pid}/cmdline").replace("\0", " ").strip()[:120]
        yield int(pid), int(fields["PPid"]), fields["Name"].strip(), cmd, hwm, rss


def main():
    try:
        os.unlink(STOP)
    except OSError:
        pass
    peaks = {"current": 0, "anon": 0, "file": 0, "shmem": 0}
    seen = {}
    start = time.monotonic()
    while not os.path.exists(STOP):
        now = time.monotonic() - start
        sample = {"t": round(now, 1), "current": int(read(f"{CG}/memory.current") or 0), **stat()}
        for key in peaks:
            peaks[key] = max(peaks[key], sample.get(key, 0))
        for pid, ppid, name, cmd, hwm, rss in procs():
            if pid == os.getpid():
                continue
            entry = seen.setdefault(pid, {"ppid": ppid, "name": name, "cmd": cmd, "hwm": 0, "first": now})
            entry["hwm"] = max(entry["hwm"], hwm)
            entry["last"] = now
        print(json.dumps(sample), flush=True)
        time.sleep(0.2)
    forkserver = {pid for pid, e in seen.items() if "forkserver" in e["cmd"] and e["ppid"] == 1}
    for pid, e in seen.items():
        if pid == 1:
            e["role"] = "worker"
        elif pid in forkserver:
            e["role"] = "forkserver"
        elif e["ppid"] in forkserver:
            e["role"] = "job"
        elif e["name"] == "dot":
            e["role"] = "dot"
        else:
            e["role"] = "otro"
    print(json.dumps({"resumen": {"peaks": peaks, "procs": {str(p): e for p, e in seen.items()}}}), flush=True)


main()
