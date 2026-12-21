import gzip, shutil, time, sys, os, random, zlib
from pathlib import Path
import pandas as pd
d = Path(sys.argv[1])
csv = d / "m1.csv"
if not csv.exists():
    rnd = random.Random(1)
    with csv.open("w", encoding="utf-8", newline="") as f:
        f.write("id,nombre,ciudad,importe,fecha,activo,codigo,nota\n")
        for i in range(1_000_000):
            f.write(f"{i},Nombre {rnd.randint(1,99999)},Ciudad {rnd.randint(1,500)},{rnd.random()*10000:.2f},2026-{rnd.randint(1,12):02d}-{rnd.randint(1,28):02d},{rnd.choice('01')},C{rnd.randint(0,10**8):08d},texto libre {rnd.randint(0,10**6)}\n")
    with csv.open("rb") as s, gzip.open(d / "m1.csv.gz", "wb", compresslevel=6) as o:
        shutil.copyfileobj(s, o)
print("csv MB", round(csv.stat().st_size/2**20,1), "gz MB", round((d/"m1.csv.gz").stat().st_size/2**20,1))
def passes(p, comp):
    t = time.perf_counter(); n = 0
    with pd.read_csv(p, chunksize=50_000, compression=comp) as r:
        for fr in r: n += len(fr)
    return time.perf_counter() - t, n
def scan(p):  # descompresión entera contando bytes (tope en la subida)
    t = time.perf_counter(); total = 0
    with gzip.open(p, "rb") as g:
        while b := g.read(1 << 20): total += len(b)
    return time.perf_counter() - t, total
for r in range(3):
    print("csv", [round(x,2) if isinstance(x,float) else x for x in passes(csv, None)],
          "csv.gz", [round(x,2) if isinstance(x,float) else x for x in passes(d/"m1.csv.gz", "gzip")],
          "scan gz", round(scan(d/"m1.csv.gz")[0],2))
