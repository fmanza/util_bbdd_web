"""Línea base de B-7: tiempo desde Process.start() hasta que el hijo tiene cargadas las operaciones (lo que hace
run_job antes de empezar) y su memoria (RSS y PSS), con spawn y con forkserver (sin y con precarga)."""
import multiprocessing as mp, statistics, sys, time
sys.path.insert(0, "/app")

def child(conn, t0):
    from app.jobs.operations import IMPLEMENTATIONS  # lo primero que hace run_job
    import util_bbdd, pandas  # noqa: F401  (las operaciones los importan al ejecutarse)
    ready = time.time() - t0
    mem = {}
    for line in open("/proc/self/smaps_rollup"):
        k, *v = line.split()
        if k in ("Rss:", "Pss:"):
            mem[k[:-1]] = int(v[0]) // 1024
    conn.send((ready, mem, len(IMPLEMENTATIONS)))
    conn.close()

def measure(ctx, n):
    times, mems = [], []
    for _ in range(n):
        a, b = ctx.Pipe(duplex=False)
        p = ctx.Process(target=child, args=(b, time.time()))
        p.start()
        if not a.poll(120): raise SystemExit(f"sin respuesta del hijo ({ctx.get_start_method()})")
        ready, mem, _ = a.recv(); p.join()
        times.append(ready); mems.append(mem)
    return times, mems

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    modes = [("spawn", None), ("forkserver", None), ("forkserver+precarga", ["app.jobs.operations", "util_bbdd", "pandas"])]
    modes = [m for m in modes if m[0] == sys.argv[2]] if len(sys.argv) > 2 else modes
    for name, preload in modes:
        ctx = mp.get_context(name.split("+")[0])
        if preload:
            ctx.set_forkserver_preload(preload)
        times, mems = measure(ctx, n)
        print(f"{name:22s} primero {times[0]:.2f}s  mediana(resto) {statistics.median(times[1:]):.3f}s  "
              f"RSS {mems[-1]['Rss']} MB  PSS {mems[-1]['Pss']} MB")
