# B-7 (W-12): línea base del arranque de un job

Medido el 2026-12-21 con la imagen `util_bbdd_web:3.4.0` (Python 3.15.3, Linux), en un contenedor desechable (`docker
run --rm`), sin tocar el worker desplegado. Script: `scripts/arranque.py`; cada modo, en su propio contenedor.

**Qué se mide**: desde `Process.start()` hasta que el hijo tiene importado `app.jobs.operations` (lo primero que hace
`run_job`), más util_bbdd y pandas. Después se lee la memoria del hijo (`/proc/self/smaps_rollup`). Son 6 hijos
seguidos por modo; se dan el primero y la mediana de los otros 5.

| Modo | Primero | Mediana (resto) | RSS hijo | PSS hijo |
|---|---|---|---|---|
| `spawn` (hoy) | 2,70 / 2,99 s | 2,50 / 2,65 s | 166 MB | 160 MB |
| `forkserver` sin precarga | 4,61 / 3,96 s | 3,07 / 3,03 s | 163 MB | 156 MB |
| `forkserver` + precarga de `app.jobs.operations`, `util_bbdd` y `pandas` | 2,79 / 2,47 s | 0,077 / 0,052 s | 135 MB | 70 MB |

Dos rondas (ronda 1 / ronda 2). Con la caché de disco fría, el primer `spawn` tardó 12,2 s, e importar las
operaciones en un proceso nuevo, 6,6 s.

**Conclusiones**:

- **Línea base**: hoy cada job tarda unos 2,5 s en arrancar, antes de conectar con nada. Todo es importación.
- Con precarga, el arranque baja un 97 % (de 2,5 s a 0,05–0,08 s). La puerta pide un 50 %.
- La memoria propia de cada hijo (PSS) baja de 160 a 70 MB: las páginas de los módulos precargados se comparten.
- `forkserver` sin precarga es peor que `spawn`: no vale la pena sin ella.
- Al precargar queda un solo hilo y no se crea ningún motor de SQLAlchemy (`app.db.session.get_engine` es perezoso).
  Por eso es seguro hacer `fork` desde el servidor.
- **Lección de la medición**: el servidor `forkserver` es único por proceso. `set_forkserver_preload` después de que
  arranque no hace nada, y la primera medición mezclada lo ocultó. Cada modo se mide en su propio proceso.

Falta la parte de fugas, que se mide en IMPLEMENT con el worker real (`PLAN_AUDIT_PLAN.md`).

## Puerta de salida con el worker real (IMPLEMENT)

Medido el 2026-12-21 con la imagen `backend-dev` de la rama y `scripts/test_medir_worker.py`: un `noop` de un paso por
job, lanzado por la API y recogido por `Worker.tick()`; duración de `started_at` a `finished_at`. Log:
`build/logs/w12_medicion.txt`.

| Método | Jobs | Primero | Mediana | p90 |
|---|---|---|---|---|
| `spawn` | 20 | 3,87 s | 3,36 s | 3,71 s |
| `forkserver` + precarga | 200 | 3,32 s | 0,16 s | 0,22 s |

**Arranque: −95 % (la puerta pide −50 %).** El primer job con `forkserver` espera la precarga, que empieza en
`Worker.start` y sigue en segundo plano (`ensure_running` no la espera).

**Fugas** (cada 20 jobs):

| | Job 1 | Job 100 | Job 200 |
|---|---|---|---|
| Worker (RSS) | 185,3 MB | 174,4 MB | 165,8 MB |
| Servidor forkserver (RSS) | 129,1 MB | 118,8 MB | 106,8 MB |
| Zombis | 0 | 0 | 0 |

Ni el worker ni el servidor crecen. Bajan porque el sistema recupera páginas compartidas que no se usan.
