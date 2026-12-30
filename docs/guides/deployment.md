# Despliegue

Referencia de producción. Para instalar paso a paso (local y servidor) empieza por
[Puesta en marcha](puesta_en_marcha.md); aquí están los detalles de cada pieza.

## Servidor interno con Docker Compose

```bash
python scripts/generate_secrets.py
docker compose up -d --build
# Arranca web (API + SPA) y worker (ejecuciones). /api/health informa "worker": "ok" cuando el worker late.
```

De `.env` (ejemplo en `.env.example`), el compose pasa a los contenedores `UBW_LOG_LEVEL`, `UBW_ORACLE_CLIENT_DIR`,
`UBW_FORWARDED_ALLOW_IPS`, tres de rate limiting, los límites de tiempo de las ejecuciones
(`UBW_JOB_TIMEOUT_SECONDS`, `UBW_JOB_TIMEOUT_OVERRIDES`, `UBW_JOB_IDLE_TIMEOUT_SECONDS`), `UBW_GRAPH_WORKERS`,
`UBW_JOB_MEMORY_LIMIT_MB` y el arranque de subprocesos (`UBW_WORKER_START_METHOD`, `UBW_ISOLATED_START_METHOD`); `UBW_TAG`, `UBW_PORT`,
`UBW_WEB_MEM_LIMIT`, `UBW_WORKER_MEM_LIMIT`, `WITH_*` y `APT_REFRESH` son del propio compose y del build. El resto de variables `UBW_*`
(worker, cuotas, límites; lista y valores por defecto en
[Arquitectura › Configuración](../architecture.md#configuración)) se fija en un `docker-compose.override.yml` junto a
`docker-compose.yml`, que Docker Compose lee automáticamente. Es un fichero local sin versionar: así
`git checkout vX.Y.Z` no choca con cambios en `docker-compose.yml`. Pon la variable en los dos servicios:

```yaml
services:
  web:
    environment:
      UBW_WORKER_CONCURRENCY: "4"
  worker:
    environment:
      UBW_WORKER_CONCURRENCY: "4"
```

La mayoría de límites de uso no necesitan tocar `.env` ni reiniciar: la variable es solo el valor por defecto y un
admin lo cambia desde *Administración* (almacenamiento y plantillas, límites y capacidad de las ejecuciones, explorador,
política de sesión y contraseñas). La columna «Uso» de [Arquitectura › Configuración](../architecture.md#configuración)
indica cuáles y dónde ([ADR-018](../adr/ADR-018-ajustes-administrables-y-memoria-por-job.md)). Los topes de memoria de
los contenedores (`UBW_WEB_MEM_LIMIT`, `UBW_WORKER_MEM_LIMIT`) no: los aplica Docker al crear el contenedor.

### Primer administrador

No hay credenciales por defecto. Tras el primer arranque, crea el administrador con el CLI (pide la contraseña dos
veces, mínimo 12 caracteres):

```bash
docker compose exec web python -m app.cli create-admin --username admin --display-name "Administración"
```

Para automatizarlo, `--password-stdin` lee la contraseña de la entrada estándar
(`printf '%s\n' "$PASS" | docker compose exec -T web python -m app.cli create-admin --username admin --password-stdin`).
El resto de usuarios se gestiona desde **Administración → Usuarios** ([guía](usuarios_y_sesiones.md)).

### Usuarios de BD para las conexiones

El explorador y el SQL libre solo leen, y el SQL libre se ejecuta en una transacción de solo lectura, pero la
protección más fuerte es que las conexiones usen un **usuario de BD con solo permisos de lectura** (`SELECT` y acceso
al catálogo). Es imprescindible en **SQL Server**, que no tiene transacciones de solo lectura. Reserva los usuarios con
escritura para las conexiones sin «Solo lectura» de las fases de migración, volcado y carga. Para aplicar
migraciones DDL, ese usuario necesita permisos de `CREATE` (tablas, índices, vistas, secuencias y triggers) en el
schema destino, y el usuario de la web, el permiso «Aplicar DDL» ([guía](migracion.md)). Para volcar datos
([guía](volcado.md)) el usuario de BD destino necesita `INSERT` (y `DELETE`/`TRUNCATE` si se vacía) y, para que
util_bbdd desactive y reactive constraints e índices, `ALTER` sobre esas tablas. Para la carga bulk
([guía](carga.md)), `INSERT`, `UPDATE` o `DELETE` sobre la tabla destino según la operación.

### Destinos y ficheros de las conexiones

- **Allowlist**: ninguna conexión de red funciona hasta que un admin añade sus destinos en *Administración →
  Destinos permitidos* (red CIDR, host o `*.dominio`). Las IP de metadatos cloud se bloquean siempre; loopback solo
  con una red explícita (`127.0.0.1/32`). Para alcanzar una BD del propio equipo con Docker Desktop, usa el host
  `host.docker.internal` y añádelo a la lista.
- **Ficheros** (SQLite, JAR de HSQLDB, certificados TLS): deben estar en `UBW_FILES_DIR` (`/data/files`, en el
  volumen `data`). Para copiarlos: `docker compose cp ./ventas.db web:/data/files/ventas.db` y, en la conexión,
  `database = ventas.db`.

### Oracle en modo thick (Instant Client)

Por defecto Oracle usa el modo **thin** de `oracledb`, que no necesita cliente y conecta con Oracle 12.1 o posterior.
El modo **thick** solo hace falta para Oracle 11g o para funciones que thin no tiene (p. ej. Native Network
Encryption). Necesita el Oracle Instant Client, que la imagen no incluye (licencia de Oracle): lo copia el admin a
`UBW_FILES_DIR`, y `oracle_client_path` es la carpeta **relativa** a `UBW_FILES_DIR`. Una ruta absoluta fuera de ella
(`C:\oracle\…`, `/opt/oracle/…`) se rechaza con «debe ser una ruta dentro de la carpeta de ficheros del servidor».

Verificado con el Instant Client 19.32 (Linux x86_64) y `oracledb` 26.0.1. Todos los comandos se ejecutan desde la
raíz del proyecto (donde está `docker-compose.yml`; si no, `no configuration file provided`).

1. **Descarga el Instant Client *Basic* para Linux** (no el de Windows: el backend corre en Linux), de la
   arquitectura del contenedor (`docker compose exec web uname -m`: `x86_64` o `aarch64`). La versión depende de la
   BD: 19 conecta con 11.2 o posterior; 21, con 12.1 o posterior; 23, con 19 o posterior. Para Oracle 11g, el 19.

2. **Descomprímelo en el volumen `data`** con un contenedor de usar y tirar. `unzip` conserva los enlaces simbólicos
   (`libclntsh.so` → `libclntsh.so.19.1`), que el Explorador de Windows rompe, y el `chown` deja la carpeta a nombre
   del usuario `app` (uid 10001). El volumen se llama `<proyecto>_data` (`docker volume ls`):

    ```bash
    docker run --rm -v util_bbdd_web_data:/data -v "$PWD:/in:ro" python:3.15.3-slim-bookworm sh -c \
      'apt-get update -qq && apt-get install -y -qq unzip &&
        unzip -q /in/instantclient-basic-linux.x64-19.32.0.0.0dbru.zip -d /data/files &&
        chown -R 10001:10001 /data/files/instantclient_19_32'
    ```

    En PowerShell, `${PWD}` en lugar de `$PWD` y todo en una línea; en Git Bash, `MSYS_NO_PATHCONV=1` delante.
    Con `docker compose cp` también se copia, pero la carpeta queda de root y, con `cap_drop: ALL`, no se puede
    borrar después desde el contenedor.

3. **Imagen con `libaio1` y la carpeta en el entorno**, en `.env`:

    ```bash
    WITH_ORACLE_THICK=true
    UBW_ORACLE_CLIENT_DIR=instantclient_19_32    # relativa a UBW_FILES_DIR
    ```

    ```bash
    docker compose build
    docker compose up -d
    ```

    El Instant Client 19 no lleva RUNPATH `$ORIGIN`: `libclntsh.so` se encuentra por `oracle_client_path`, pero sus
    dependencias (`libnnz19.so`) solo por `LD_LIBRARY_PATH`, que tiene que existir al arrancar el proceso. El
    *entrypoint* la monta con `UBW_ORACLE_CLIENT_DIR`; las pruebas de conexión y los jobs la heredan.

    Si la imagen se construyó sin `libaio1`, el arranque lo avisa en el log (`docker compose logs web`): «la imagen no
    tiene libaio.so.1». `docker build` no lee `.env`: necesita `--build-arg WITH_ORACLE_THICK=true`.

4. **Comprueba que carga** antes de tocar la conexión. `docker compose exec` no pasa por el *entrypoint*, así que la
   prueba toma `LD_LIBRARY_PATH` del proceso de la aplicación (PID 1):

    ```bash
    docker compose exec web sh -c '
      L=$(tr "\0" "\n" </proc/1/environ | grep ^LD_LIBRARY_PATH= | cut -d= -f2-); echo "$L"
      LD_LIBRARY_PATH="$L" python -c "import oracledb; \
        oracledb.init_oracle_client(lib_dir=\"/data/files/instantclient_19_32\"); print(oracledb.clientversion())"'
    ```

    Debe imprimir `/data/files/instantclient_19_32` y `(19, 32, 0, 0, 0)`. Repite con `worker` en lugar de `web`.

5. **En la conexión Oracle**: `oracle_client_path = instantclient_19_32` (sin `/data/files/`, la misma carpeta que
   `UBW_ORACLE_CLIENT_DIR`) y `oracle_client_mode = thick` (antes de la 3.0.0, `oracle_thick_mode`). Guarda y pulsa
   *Probar conexión*. Si no carga el cliente, *Administración → Imagen del servidor* dice qué pieza falta.

**Cambiar de versión**: descomprime la nueva (paso 2), cambia `UBW_ORACLE_CLIENT_DIR` y `docker compose up -d`, y
actualiza `oracle_client_path` en las conexiones. Para borrar la antigua:
`docker compose exec web rm -rf /data/files/instantclient_19_32`. Si se copió con `docker compose cp` (de root),
primero `docker compose exec -u root web find /data/files/<carpeta> -mindepth 1 -delete` y después
`docker compose exec web rmdir /data/files/<carpeta>`.

El modo thick se inicializa una vez por proceso y no se puede volver a thin. La web abre cada prueba de conexión y cada
ejecución en un subproceso propio (ADR-002), así que las conexiones thin y thick conviven sin problema. Como
`LD_LIBRARY_PATH` es una sola, hay **un Instant Client por despliegue**: todas las conexiones thick usan el mismo.

## Detrás de un proxy inverso con TLS

Por defecto el puerto se publica solo en `127.0.0.1:8080`. Para acceso desde la red, pon delante un **proxy
inverso con TLS** (nginx, Caddy, Traefik) y no expongas el contenedor directamente. Con TLS la aplicación usa cookies
`__Host-ubw_session` y `__Host-ubw_csrf` (`Secure`, `Path=/`, sin `Domain`) y envía HSTS; sin HTTPS el navegador no
las guarda (salvo en `localhost`).

### nginx

```nginx
server {
    listen 443 ssl;
    server_name util-bbdd.example.internal;
    # ssl_certificate / ssl_certificate_key …
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;  # mismo id en los logs del proxy y de la aplicación
        proxy_buffering off;                        # SSE de progreso (Fase 3)
        client_max_body_size 1m;                    # JSON: FastAPI lee el cuerpo en memoria antes de autenticar
    }
    # Solo las subidas (carga y plantillas) admiten ficheros grandes.
    location ~ ^/api/v1/(projects/\d+/(uploads|document-templates)|admin/document-templates)$ {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
        client_max_body_size 51m;                   # «Tamaño máximo de un fichero» + margen (1025m para 1 GB)
        proxy_request_buffering off;                # la subida pasa a la aplicación sin copiarse antes en el proxy
        proxy_read_timeout 600s;                    # comprobar un fichero grande tras recibirlo lleva su tiempo
    }
    location = /metrics {
        allow 10.0.0.0/8;                           # solo el Prometheus de la red interna
        deny all;
        proxy_pass http://127.0.0.1:8080;
    }
}
```

### Caddy

```caddyfile
util-bbdd.example.internal {
    # Solo las subidas (carga y plantillas) admiten ficheros grandes; el JSON se lee en memoria antes de autenticar.
    @uploads path_regexp ^/api/v1/(projects/\d+/(uploads|document-templates)|admin/document-templates)$
    request_body @uploads {
        max_size 51MB   # «Tamaño máximo de un fichero» + margen (1025MB para 1 GB)
    }
    @other not path_regexp ^/api/v1/(projects/\d+/(uploads|document-templates)|admin/document-templates)$
    request_body @other {
        max_size 1MB
    }
    @metrics path /metrics
    handle @metrics {
        @outside not remote_ip 10.0.0.0/8
        respond @outside 403
        reverse_proxy 127.0.0.1:8080
    }
    reverse_proxy 127.0.0.1:8080 {
        flush_interval -1   # SSE sin búfer
    }
}
```

### IP real del cliente

uvicorn solo atiende `X-Forwarded-For`/`X-Forwarded-Proto` de las IP de `FORWARDED_ALLOW_IPS` (en el compose,
`UBW_FORWARDED_ALLOW_IPS`, `127.0.0.1` por defecto). Con el proxy en el mismo equipo y el puerto publicado por
Docker, las peticiones llegan desde la pasarela de la red de Docker: indica su IP o red
(`UBW_FORWARDED_ALLOW_IPS=172.16.0.0/12`). Sin eso, el rate limiting por IP y la auditoría ven la IP del proxy para
todos los usuarios y HSTS no se envía.

Si subes el tamaño máximo de un fichero de carga, sube también el límite de cuerpo del proxy (nginx responde 413
antes de llegar a la aplicación). Los ficheros subidos se guardan en el volumen del workspace y cuentan para la cuota
del usuario. Para ficheros de cientos de MB, ver [Ficheros grandes en la carga](#ficheros-grandes-en-la-carga).

### Ficheros grandes en la carga

Los límites de la carga se cambian sin reiniciar en *Administración → Almacenamiento → Carga de ficheros* (ADR-012):
tamaño máximo de un fichero (`UBW_UPLOAD_MAX_MB`, 50 MB por defecto, hasta 2048), tamaño descomprimido de un Excel
(`UBW_UPLOAD_MAX_UNCOMPRESSED_MB`, 300) y filas máximas (`UBW_BULK_MAX_ROWS`, 1 000 000). Las variables son el valor
por defecto. Para subir CSV de, por ejemplo, 1 GB:

- **Proxy**: `client_max_body_size 1025m` (y `proxy_request_buffering off`) en nginx o `max_size 1025MB` en Caddy, y
  tiempos de espera holgados. Una subida de 1 GB tarda minutos por una red lenta.
- **Disco**: el multipart se recibe en un temporal del volumen workspace (`TMPDIR=<workspace>/.tmp`, que crea el
  *entrypoint*; `/tmp` es un `tmpfs` en memoria) y después se copia a `uploads/`. Durante la subida el fichero ocupa
  el doble. Fuera de Docker, apunta `TMPDIR` a un disco con espacio. Sube también la cuota del usuario.
  Antes de recibir nada, la app rechaza la subida sin sesión (401), sin token CSRF (403), sin `Content-Length`
  (411) o con un `Content-Length` por encima del máximo (413): sin sesión no se escribe ni un byte en disco.
- **Memoria**: un CSV, un `.csv.gz` o un Parquet se leen y se cargan por bloques de 50 000 filas, sin tenerlos enteros
  en memoria. Un **Excel** sí se lee entero: cada MB descomprimido son unos 4 MB de memoria (291 MB descomprimidos, el
  tope por defecto, son 1,2 GB). Un UPDATE o DELETE con **plan paralelo** de más de un hilo también junta el fichero
  (1M de filas de CSV: 0,5 GB); el INSERT paralelo va por bloques. Para ficheros grandes, CSV, `.csv.gz` o Parquet.
- **Tope de memoria de los contenedores**: `web` tiene 2 GB (`UBW_WEB_MEM_LIMIT` en `.env`); si una petición pasa de
  ahí, el núcleo mata el contenedor y Docker lo reinicia, sin afectar a otros procesos del servidor. La validación de
  la subida de un Parquet de 1M de filas llega a unos 435 MB. Si subes el tamaño descomprimido máximo por encima de
  300 MB, sube también este tope. `worker` tiene 4 GB, sin swap (`UBW_WORKER_MEM_LIMIT`; `0` = sin tope). El tope es
  del contenedor entero: unos 0,25 GB del worker más lo de los jobs en curso (`UBW_WORKER_CONCURRENCY`, 2 por
  defecto). Con los topes por defecto de la carga, el job más grande medido es el Excel al tope descomprimido
  (1,2 GB); dos a la vez, 2,3 GB. Si subes la concurrencia o el tamaño descomprimido máximo, calcula
  **0,25 GB + concurrencia × 1,25 × pico del job**, con el pico de la tabla o, para un Excel, 4 × su tamaño
  descomprimido. Si un job pasa del tope, el núcleo lo mata a él (no al worker ni a los demás jobs) y la ejecución
  queda fallida con el código `out_of_memory` y un mensaje que pide menos datos o subir el tope. Si un admin sube la
  concurrencia en *Administración → Límites de las ejecuciones → Capacidad*, sube también este tope (se aplica al
  crear el contenedor, no desde la web).

  | Job (1 a la vez, medido el 2026-12-22) | Pico del job |
  |---|---|
  | Carga de 1M de filas en CSV, `.csv.gz` o Parquet (vista previa y carga) | 0,27–0,43 GB |
  | Carga de un Excel al tope descomprimido por defecto (661 000 filas, 291 MB) | 1,2 GB |
  | UPDATE de 1M de filas con plan paralelo de 4 hilos (PostgreSQL) | 0,49 GB |
  | Volcado de 2M de filas y 500 MB de LOB, 4 tablas en paralelo y lotes de 100 000 filas | 0,80–0,86 GB |
  | Documentación de 500 / 2000 tablas (4 formatos y diagramas) | 0,4 / 0,84 GB (más `dot`, hasta 0,43 GB) |
  | Grafo, comparación o plan de migración de 500 tablas | ≤ 0,26 GB |

  Además, cada ejecución puede tener su propio tope (*Administración → Límites de las ejecuciones → Capacidad*, o
  `UBW_JOB_MEMORY_LIMIT_MB`): el worker la detiene con `job_memory_limit` si pasa de él, sin afectar a las demás. Se
  mide cada segundo, así que no sustituye al tope del contenedor: fija este mayor que el tope por ejecución × los jobs
  simultáneos. Para elegir los valores, el log del worker registra el pico de cada job («Memoria del job»,
  `peak_rss_mb`).
- **Tiempo**: la vista previa recorre el fichero entero (filas y coincidencias por clave primaria) y la carga lo
  vuelve a leer. La carga tiene 6 h y la vista previa el límite general (1 h); si la vista previa puede pasar de una
  hora, sube su límite en *Administración → Límites de las ejecuciones* (o, como valor por defecto,
  `UBW_JOB_TIMEOUT_OVERRIDES={"bulk_preview": 7200}` en `.env`) ([ADR-017](../adr/ADR-017-limites-de-tiempo-de-los-jobs.md)).
- **Destino**: sin plan paralelo la carga va en **una sola transacción**. Con millones de filas el motor necesita
  espacio de deshacer y de log (undo/redo de Oracle, log de transacciones de SQL Server, WAL de PostgreSQL); si no lo
  tiene, parte el fichero.

## Cabeceras y rate limiting

La aplicación pone CSP (`script-src 'self'` más el hash `sha256` del puente del visor Markdown, sin
`'unsafe-inline'`; `frame-ancestors 'none'`), `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`,
COOP/CORP, `Cache-Control: no-store` en `/api` y HSTS en producción con HTTPS; el proxy no necesita añadirlas (si lo
hace, que no las duplique con otros valores). Una CSP añadida por el proxy se aplica **además** de la de la
aplicación: si no autoriza ese hash, los enlaces y el botón «Copiar» del visor Markdown dejan de funcionar. Revisión
de seguridad: [ASVS L2](../security/ASVS_L2.md).

Límites en memoria del proceso `web` (429 con `Retry-After`):

| Variable | Por defecto | Qué limita |
|---|---|---|
| `UBW_RATE_LIMIT_ENABLED` | `true` | `false` desactiva todos los límites de peticiones |
| `UBW_RATE_LIMIT_API_PER_MINUTE` | 600 | Peticiones a `/api` por sesión válida |
| `UBW_RATE_LIMIT_ANONYMOUS_PER_MINUTE` | 300 | Peticiones a `/api` sin sesión, por IP |
| `UBW_RATE_LIMIT_LOGIN_PER_MINUTE` | 30 | Intentos de inicio de sesión por IP |
| `UBW_RATE_LIMIT_LOGIN_FAILURES` | 10 | Inicios de sesión fallidos por IP en 15 min (además del bloqueo por cuenta) |
| `UBW_RATE_LIMIT_UPLOADS_PER_HOUR` | 60 | Subidas por sesión |
| `UBW_RATE_LIMIT_ENABLED` | `true` | Desactivarlo solo si el proxy ya limita |

Las de anónimas y de inicio de sesión (`UBW_RATE_LIMIT_ANONYMOUS_PER_MINUTE`, `UBW_RATE_LIMIT_LOGIN_PER_MINUTE` y
`UBW_RATE_LIMIT_LOGIN_FAILURES`) se fijan en `.env`; el resto, en el `docker-compose.override.yml`
([ver arriba](#servidor-interno-con-docker-compose)). Los contadores se reinician al reiniciar `web` y, con varios procesos de la
API, cada uno lleva su cuenta.

Desde la web (*Administración → Sesiones*, permiso `sessions.manage`) un admin cambia los cinco límites sin reiniciar,
dentro de un rango propio: API 120–6000/min, sin sesión 60–3000/min, login 5–60/min, fallidos 3–50 y subidas
10–1000/h ([ADR-018](../adr/ADR-018-ajustes-administrables-y-memoria-por-job.md)). Las variables quedan como valor por
defecto. `UBW_RATE_LIMIT_ENABLED` solo se cambia en la variable.

## Logs y métricas

- **Logs**: una línea JSON por evento en la salida estándar (`docker compose logs web worker`). Cada petición a `/api`
  escribe `app.access` con método, ruta plantilla (`/api/v1/runs/{run_id}`), estado, milisegundos y `request_id`; el
  mismo `request_id` va en la cabecera `X-Request-ID` y en los errores (la SPA lo muestra como «Referencia»). Si el
  proxy envía `X-Request-ID` válido (8–64 caracteres `A-Za-z0-9._-`), se reutiliza.
- **Métricas Prometheus** en `GET /metrics`, desactivadas por defecto. Para activarlas, descomenta el secret
  `ubw_metrics_token` en `docker-compose.yml` (lo crea `scripts/generate_secrets.py` en `secrets/metrics_token.txt`)
  y configura el *scrape* con `authorization: { credentials_file: … }`. Series: `ubw_http_requests_total` y
  `ubw_http_request_duration_seconds` por método, ruta plantilla y estado; `ubw_rate_limited_total` por regla;
  `ubw_runs` por estado y operación; `ubw_worker_heartbeat_age_seconds`; `ubw_info` con las versiones. No llevan
  usuarios, proyectos ni identificadores.

## Variantes de imagen

| Variante | Comando | Tamaño |
|---|---|---|
| Base | `docker compose build` | ≈ 790 MB (medido en 1.21.0) |
| Con HSQLDB (JRE + jaydebeapi) y/o ODBC para SQL Server (msodbcsql18 + `pyodbc`) | `WITH_HSQLDB=true WITH_ODBC=true docker compose build` | ≈ 1,06 GB con las dos (1.0.0) |
| Con Oracle thick (`libaio1`; el Instant Client va aparte, [ver arriba](#oracle-en-modo-thick-instant-client)) | `WITH_ORACLE_THICK=true docker compose build` | Sin medir (solo añade `libaio1`) |

Verificado en la 1.0.0 contra el bench: HSQLDB 2.7.4 por JDBC (el JAR del driver va en `UBW_FILES_DIR`, parámetro
`jdbc_jar`) y SQL Server 2022 con `driver = pyodbc` y `odbc_driver = ODBC Driver 18 for SQL Server` (antes de la
3.0.0, `sql_server_driver` y `driver_name`). `odbc_driver` es opcional: sin él se usa el «ODBC Driver NN for SQL
Server» más reciente instalado (en la imagen con `WITH_ODBC`, el 18). Un `odbc_driver` explícito manda siempre.

Si se hacen **cargas bulk en SQL Server**, conviene la imagen con `WITH_ODBC=true` y conexiones con `pyodbc`: con
`pymssql` la carga es de 6 a 18 veces más lenta ([rendimiento de la carga](carga.md#rendimiento-por-motor)). La
imagen por defecto no lo incluye por la licencia de `msodbcsql18` (hay que aceptarla al construir) y el tamaño.

## Copias de seguridad

```bash
# En caliente: instantánea consistente de config.db (API backup de sqlite3), workspace y UBW_FILES_DIR.
docker compose exec web python -m app.cli backup              # → /data/backups/ubw-backup-<UTC>/
docker compose cp web:/data/backups/ubw-backup-<UTC> ./copias/
docker compose exec web python -m app.cli verify-backup --from /data/backups/ubw-backup-<UTC>
```

Lo que se borre mientras se copia (una ejecución que purga la retención) se omite, con un aviso en el log.

`--dest <carpeta>` deja la copia en otra carpeta del contenedor (por defecto, `<UBW_DATA_DIR>/backups`). Cada copia
tiene `config.db`, `workspace.tar.gz`, `files.tar.gz` y `manifest.json` (versión, revisión de Alembic y
SHA-256 de cada fichero). Las ejecuciones en curso pueden quedar incompletas en el tar del workspace. Borra las copias
antiguas de `/data/backups` (ocupan el volumen `data`).

**Los secretos no van en la copia**: guarda aparte `secrets/fernet_keys.txt` y `secrets/app_secret_key.txt` (y
`metrics_token.txt`). Sin la clave Fernet con la que se cifraron, las contraseñas de las conexiones restauradas no se
pueden descifrar.

Restaurar, con la aplicación parada:

```bash
docker compose stop
docker compose run --rm --no-deps -v "$PWD/copias:/restore:ro" web \
    python -m app.cli restore --from /restore/ubw-backup-<UTC> --force
docker compose up -d        # aplica las migraciones pendientes si la copia es de una versión anterior
```

Restaurar una copia recupera también los tokens de API que se revocaron después de hacerla: revísalos en
*Administración → Sesiones*.

`restore` valida el manifiesto y los `tar` antes de tocar nada, guarda la `config.db` actual como
`config.db.pre-restore-<UTC>`, se niega si hay un worker latiendo y rechaza copias de una versión más nueva.

## Prueba de carga

`scripts/load_test.py` (`httpx2` del grupo `dev`, sin dependencias nuevas) simula N usuarios con sesión propia que navegan y lanzan
`noop`. Resultado en la 1.0.0 (Docker Desktop en un portátil, cliente en el mismo equipo, 20 usuarios, 60 s):

| Escenario | Peticiones/s | p95 peor lectura | Errores 5xx |
|---|---|---|---|
| Solo lecturas (`--launch-ratio 0`) | 82 | 104 ms (proyectos) | 0 |
| Con ~85 lanzamientos de `noop` por minuto (por defecto) | 78 | 591 ms (historial del proyecto) | 0 |

Con lanzamientos continuos cada job es un subproceso Python (ADR-002) que compite por la CPU con la API; es un
escenario de estrés, no de uso normal. Repite la prueba en el servidor real antes de dimensionarlo.

```bash
cd backend && uv run --frozen python ../scripts/load_test.py --base https://util-bbdd.example.internal \
    --user carga --users 20 --duration 60 < contraseña.txt
```

## Actualizar

```bash
git fetch --tags && git checkout vX.Y.Z   # una versión etiquetada; UBW_TAG=X.Y.Z en .env
docker compose build        # descarga util_bbdd de su release de GitHub (hash fijado en uv.lock)
docker compose up -d        # entrypoint aplica alembic upgrade head
```

Publicar la versión y desplegarla paso a paso: [Publicar una versión](publicar_version.md).

Antes, haz una copia (`app.cli backup`). Rollback: volver a la imagen anterior y restaurar la copia (o, si solo hubo
migraciones, `docker compose run --rm web alembic downgrade <rev>` con la imagen **nueva**, antes de arrancar la
anterior).

Última revisión de Alembic de cada versión (la `<rev>` a la que bajar para volver a ella):

| Versiones | Revisión | Qué añade |
|---|---|---|
| 1.0.0 | `0008` | Carga bulk (`0008_uploads`) |
| 1.1.0 – 1.6.0 | `0010` | Plantillas de documento (`0009`) y almacenamiento administrable (`0010`) |
| 1.7.0 – 1.20.0 | `0011` | Retira `encoding_errors` de las conexiones MariaDB guardadas |
| 1.21.0 – 1.21.1 | `0012` | `users.color_scheme` (tema de cada usuario; `auto` en las cuentas existentes) |
| 1.22.0 – 1.24.0 | `0013` | `audit_log.actor_name` (nombre del actor en la auditoría, rellenado en los eventos existentes; ADR-013) |
| 2.0.0 | `0015` | Roles con permisos (`0014`, ADR-014) y `users.language` (`0015`) |
| 2.1.0 – 2.1.1 | `0016` | `runs.error_detail` (motivo del fallo como clave y parámetros; ADR-015) |
| 2.2.0 – 2.15.0 | `0017` | Quita `users.role` y `users.can_*` (sin uso desde ADR-014); recrea `users` sin tocar sus filas hijas |
| 3.0.0 | `0018` | Parámetros de las conexiones guardadas con los nombres de util_bbdd 8 (no toca las contraseñas) |
| 3.0.1 – 3.5.0 | `0019` | Oracle con `oracle_client_path`: `oracle_client_mode = thick`, el modo que usaba con util_bbdd 7.x (la bajada no cambia nada) |
| 3.6.0 | `0021` | Ejecuciones guardadas (`0020`, tabla `run_presets`), notificaciones y `users.notify_runs` (`0021`); la bajada a la `0019` las borra |
| 3.7.0 | `0022` | Ejecuciones programadas (tabla `run_schedules`) y `runs.schedule_name`; la bajada a la `0021` las borra |
| 3.8.0 – 4.2.0 | `0023` | Tokens de API (tabla `api_tokens`); la bajada a la `0022` los borra |

Los `downgrade` de `0022`, `0021`, `0016`, `0015`, `0014`, `0013`, `0012` y, desde la 1.21.1, de `0010`, `0007`, `0006` y `0005` usan
`ALTER TABLE … DROP COLUMN`, que necesita SQLite 3.35 o posterior; la imagen de la 1.21.0 trae la 3.40.1. Si cambias
la imagen base, comprueba la versión con `docker compose exec web python -c "import sqlite3; print(sqlite3.sqlite_version)"`.

> **Bajar por debajo de la `0010`**: hazlo con una imagen 1.21.1 o posterior. En las anteriores, esos `downgrade`
> recreaban la tabla `users` y su `DROP TABLE` borraba en cascada las sesiones, conexiones y proyectos de cada usuario.

> **Volver de la 2.2.0 a una anterior**: primero `alembic downgrade 0016` con la imagen **2.2.0** (la anterior no
> conoce la `0017`). La bajada repone `users.role` y `users.can_*` desde el rol de cada usuario: un administrador
> queda con los tres permisos, como en la bajada de la `0014`. Desde la 2.2.0 las migraciones se ejecutan con
> `foreign_keys=OFF` y comprueban `foreign_key_check` al terminar.

> **Volver de la 3.0.0 a la 2.15.0**: primero `alembic downgrade 0017` con la imagen **3.0.0**: devuelve a las
> conexiones los nombres de util_bbdd 7 (`tls_mode` → `sslmode`…). Los parámetros que util_bbdd 8 retiró no se
> reponen, y el cifrado vuelve a su forma más cercana de la 2.x (en Oracle, cualquier `tls_mode` distinto de
> `disable` vuelve como `protocol = tcps`). Haz antes una copia (`app.cli backup`).

**De 0.x a 1.0.0**: las cookies pasan a llamarse `__Host-ubw_session`/`__Host-ubw_csrf`, así que todos los usuarios
vuelven a iniciar sesión; las contraseñas nuevas o cambiadas se comprueban contra la lista de contraseñas comunes; el
build ya no usa `vendor/` y necesita acceso a `github.com` (además de PyPI).
