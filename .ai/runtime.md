# Runtime (contexto para IAs)

## Procesos

| Proceso | Comando | Puerto |
|---|---|---|
| API (`web`) | `uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080 --proxy-headers` | 8080 (publicado en 127.0.0.1) |
| Worker | `python -m app.jobs.worker` (perfil compose `worker`) | — |
| Frontend dev | `npm run dev` (Vite, proxy `/api` → 127.0.0.1:8000) | 5173 |

`entrypoint.sh` ejecuta `alembic upgrade head` antes de cualquier proceso.

## Volúmenes y secretos

- `data` → `/data/config.db` (SQLite WAL; no copiar solo el `.db`, usar `.backup`).
- `workspace` → `/workspace/users/{user_id}/projects/{project_id}/runs/...`.
- Docker secrets: `/run/secrets/ubw_app_secret_key`, `/run/secrets/ubw_fernet_keys` (leídos por pydantic-settings
  con prefijo `UBW_`).

## Drivers en la imagen

| Motor | Driver | Nativo |
|---|---|---|
| MariaDB | `mariadb` (sync), `aiomysql` | `libmariadb3` |
| MySQL | `pymysql[rsa]`, `aiomysql` | — |
| Oracle | `oracledb` (thin; thick con `WITH_ORACLE_THICK=true`) | `libaio1` en la variante; Instant Client en `UBW_FILES_DIR` |
| PostgreSQL | `psycopg[binary]`, `psycopg-pool`, `asyncpg` | — |
| SQL Server | `pymssql` (por defecto); `pyodbc`/`aioodbc` con `WITH_ODBC=true` | `msodbcsql18` solo en la variante |
| SQLite | `sqlite3`, `aiosqlite` | — |
| HSQLDB | `jaydebeapi` con `WITH_HSQLDB=true` | JRE |

Graphviz (`dot`) está en la imagen para los grafos y diagramas de documentación.

Oracle thick: instalar el Instant Client solo según `docs/guides/deployment.md` › *Oracle en modo thick* (ver
`.github/instructions/docker.instructions.md`).

## Contenedor local en el equipo de desarrollo (Windows)

- `docker compose build` funciona con Docker Compose 5.6.1 y buildx 0.38.1 (comprobado el 2026-12-30) y toma los
  `build-arg` de `.env`. Antes fallaba por *bake* («additional privileges requested: --allow=fs.read=…»); si vuelve a
  pasar, construye con `docker build` y levanta con `docker compose up -d --no-build`.
- `.env` (git-ignored) fija `UBW_TAG`, `UBW_PORT=8081` (el 8080 lo usa otro proyecto), `WITH_ORACLE_THICK=true` y
  `UBW_ORACLE_CLIENT_DIR=instantclient_19_32`. `docker build` **no** lee `.env`: pasa los `build-arg` a mano.
- Actualizar a una versión: subir `UBW_TAG` en `.env` y

```powershell
docker build -f docker/Dockerfile --target runtime --build-arg WITH_ORACLE_THICK=true -t util_bbdd_web:<versión> .
docker compose up -d --no-build
curl.exe -s http://127.0.0.1:8081/api/health   # worker puede salir "stale" unos segundos tras arrancar
```

## Validación sin uv local

```bash
docker build -f docker/Dockerfile --target backend-dev -t util_bbdd_web:backend-dev .
docker run --rm -v "$PWD/backend:/src/backend" -v "$PWD/openapi:/src/openapi" util_bbdd_web:backend-dev uv run --frozen pytest
```
