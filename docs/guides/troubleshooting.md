# Solución de problemas

## Errores y diagnóstico

| Síntoma | Causa probable | Solución |
|---|---|---|
| `docker compose up` falla con `secret … not found` | No existen `secrets/*.txt` | `python scripts/generate_secrets.py` |
| `/api/health` → `"status": "degraded"`, `"database": "error"` | Volumen `data` no escribible o NFS/CIFS | Usar volumen con nombre local; comprobar permisos del uid 10001 |
| `database is locked` en logs | Escritura larga en SQLite. El worker lo registra («Fallo de config.db; se reintenta») y sigue con sus jobs | Transacciones cortas; `busy_timeout` ya es 5 s; revisar jobs que escriben progreso fila a fila |
| `npm install` falla con `ERESOLVE` y TypeScript | TypeScript 6/7 no soportado por openapi-typescript / typescript-eslint | Mantener `typescript` 5.9 (ADR-001) |
| `uv lock` falla por `exclude-newer` | Una dependencia exige una versión más nueva que el corte | Adelantar el corte o añadir una excepción justificada y fechada en `exclude-newer-package` (hoy no hay ninguna; ver el comentario de `[tool.uv]` en `backend/pyproject.toml`) |
| Build de la imagen falla compilando `mariadb` | Falta `libmariadb-dev` en la etapa de build | Ya incluido en `backend-build`; en CI o local, instalar `libmariadb-dev` |
| SQL Server con `pyodbc` falla al conectar | Imagen sin ODBC | `WITH_ODBC=true docker compose build` o usar `pymssql` (por defecto) |
| HSQLDB no disponible | Imagen sin JRE | `WITH_HSQLDB=true docker compose build` |
| «`oracle_client_path` debe ser una ruta dentro de la carpeta de ficheros del servidor» | Ruta absoluta o fuera de `UBW_FILES_DIR` | Copiar el Instant Client a `/data/files` e indicar la carpeta relativa ([Oracle thick](deployment.md#oracle-en-modo-thick-instant-client)) |
| Volcado a MariaDB/MySQL: «util_bbdd falló (InterfaceError)», con `Lost connection to server during query` en `volcado.jsonl` | `read_timeout` de 30 s por defecto en util_bbdd; las consultas al catálogo esperan a los bloqueos del vaciado o de los índices secundarios | Subir `read_timeout` y `write_timeout` en la conexión destino (p. ej. `600`), repetir la vista previa y volcar ([volcado](volcado.md#2-volcar)) |
| Carga en MariaDB/MySQL terminada con el aviso «Carga confirmada sin verificar» y «Filas después» en «—» (hasta la 1.10.0, ejecución fallida con «util_bbdd falló (InterfaceError)» aunque `carga.jsonl` dice `status: ok`) | El `COUNT(*)` de la tabla tras la carga supera el `read_timeout` de 30 s en una tabla grande; las filas **sí** quedaron confirmadas | **No repitas la carga** (duplicarías filas): cuenta la tabla en el destino. Para las siguientes, sube `read_timeout` en la conexión destino (p. ej. `600`) ([carga](carga.md#4-resultado)) |
| Oracle thick: «El servidor no puede cargar el Oracle Instant Client» (código `oracle_client_failed`; hasta util_bbdd 11.2.7, «No se pudo conectar») | Falta `libaio` en la imagen o la carpeta del cliente no es correcta | *Administración → Imagen del servidor* dice qué pieza falta; el `DPI-1047` exacto y su solución, en las filas siguientes |
| Oracle thick: `DPI-1047` / `libaio.so.1: cannot open shared object file` | Imagen sin `libaio1` | `WITH_ORACLE_THICK=true docker compose build` |
| Oracle thick: `DPI-1047` / `libclntsh.so: cannot open shared object file` | Instant Client de Windows, de otra arquitectura, o descomprimido sin enlaces simbólicos | Instant Client Linux de la arquitectura del contenedor, descomprimido con `unzip` ([Oracle thick](deployment.md#oracle-en-modo-thick-instant-client), paso 2) |
| Oracle thick: `DPI-1047` / `libclntsh.so: file too short` | Instant Client Linux descomprimido en Windows (Explorador, 7-Zip) y copiado después: cada enlace simbólico (`libclntsh.so`, `libocci.so`…) quedó como un fichero de texto de 15-21 bytes con el nombre de su destino | Volver a descomprimir el zip con `unzip` ([Oracle thick](deployment.md#oracle-en-modo-thick-instant-client), paso 2) o rehacer los enlaces en el volumen: `docker run --rm -v util_bbdd_web_data:/data python:3.15.3-slim-bookworm sh -c 'cd /data/files/instantclient_19_32 && for f in $(find . -maxdepth 1 -type f -size -100c -name "*.so*"); do t=$(cat "$f"); [ -f "$t" ] && ln -sf "$t" "$f"; done && chown -R 10001:10001 .'` |
| Oracle thick: `DPI-1047` / `libnnz19.so: cannot open shared object file` | `UBW_ORACLE_CLIENT_DIR` vacía o distinta de `oracle_client_path` (falta en `LD_LIBRARY_PATH`) | Fijarla en `.env` y `docker compose up -d` ([Oracle thick](deployment.md#oracle-en-modo-thick-instant-client), paso 3) |
| El contenedor `web` no arranca: `MissingSecretKeyError` | Producción sin `ubw_app_secret_key` | `python scripts/generate_secrets.py` y comprobar `secrets:` en compose |
| El login no persiste o no se mantiene la sesión (vuelve a `/login`) | Acceso por HTTP sin TLS a un host que no es `localhost`/`127.0.0.1`: el navegador no guarda cookies `Secure` | Acceder por el proxy TLS; solo en desarrollo local `UBW_ENVIRONMENT=development` quita `Secure` |
| «Token CSRF ausente o no válido» (403) | Cookie `ubw_csrf` borrada o de otra sesión | Recargar la página; el login pide un token nuevo con `GET /api/v1/auth/csrf` |
| Un usuario no puede entrar con la contraseña correcta | Bloqueo temporal tras 5 fallos (`UBW_LOGIN_*`) | Esperar el bloqueo, o que un admin le restablezca la contraseña (quita el bloqueo) |
| Se ha perdido la contraseña del único admin | — | `docker compose exec web python -m app.cli create-admin --username otro-admin` y reactivar o restablecer desde la web |
| Prueba de conexión: «El destino no está en la lista de destinos permitidos» | Allowlist vacía o sin ese host | Un admin añade el host o la red en *Destinos permitidos* |
| Prueba de conexión: «El driver del motor no está instalado» | Imagen sin el driver (p. ej. HSQLDB o `pyodbc`) | Ver la ficha del motor; imagen `WITH_HSQLDB=true` o `WITH_ODBC=true` |
| «No se puede descifrar la contraseña guardada» | Se retiró una clave de `fernet_keys.txt` sin `rotate-secrets` | Restaurar la clave antigua, ejecutar `rotate-secrets` y retirarla después; o reintroducir la contraseña |
| La API no arranca: `UBW_FERNET_KEYS … obligatoria` | Producción sin el secret `ubw_fernet_keys` | `python scripts/generate_secrets.py` |
| Desde Docker no conecta con una BD en `127.0.0.1` del host | Dentro del contenedor, `127.0.0.1` es el propio contenedor | Usar `host.docker.internal` (Docker Desktop) o la IP del host, y añadirlo a la allowlist |
| Las ejecuciones se quedan «En cola» | No hay worker (`/api/health` → `"worker": "absent"` o `"stale"`) | `docker compose up -d worker` y `docker compose logs worker` |
| Ejecución «Fallida» con `interrupted` | El worker se reinició con el job en curso. Si se reinicia en menos de 30 s, la ejecución puede seguir «En curso» unos 6 minutos antes de cerrarse | Relanzar la ejecución |
| Ejecución «Fallida» con `job_timeout` («Superó el tiempo máximo de esta operación») | Superó el límite de la operación (6 h documentación, grafos, comparación, volcado y carga bulk; 1 h el resto) | Reducir el alcance (una tabla, un filtro) o subir el de esa operación en *Administración → Límites de las ejecuciones* ([ADR-017](../adr/ADR-017-limites-de-tiempo-de-los-jobs.md)); lo generado se conserva |
| Grafo «Fallido» con `job_idle_timeout` («Se detuvo tras 30 min sin progreso») | Una tabla no terminó de dibujarse en `UBW_JOB_IDLE_TIMEOUT_SECONDS` | Grafo de esa tabla con menos niveles o sin ángulo recto; o subir o desactivar (`0`) la parada por inactividad en *Administración → Límites de las ejecuciones* |
| Ejecución «Fallida» con `job_memory_limit` («Superó la memoria máxima por ejecución») | El job y sus procesos hijos pasaron de `UBW_JOB_MEMORY_LIMIT_MB` (o del valor de la web) | Reducir el alcance (una tabla, un filtro, sin plan paralelo); o subir la memoria máxima en *Administración → Límites de las ejecuciones → Capacidad* y, si hace falta, `UBW_WORKER_MEM_LIMIT`. El pico de cada job está en el log del worker («Memoria del job») |
| Ejecución «Fallida» con `out_of_memory` («El job superó la memoria del worker y el sistema lo detuvo») | El contenedor `worker` llegó a su tope (`UBW_WORKER_MEM_LIMIT`, 4 GB por defecto) y el núcleo mató ese job; los demás siguen | Menos datos (fichero más pequeño, CSV en lugar de Excel, menos tablas o formatos) o subir `UBW_WORKER_MEM_LIMIT` y recrear el contenedor ([Despliegue › Ficheros grandes en la carga](deployment.md#ficheros-grandes-en-la-carga)); un tope por ejecución menor lo para antes y con mejor mensaje |
| Lanzar ejecución → 409 «Cuota de almacenamiento superada» | El usuario supera su cuota (la global de *Administración → Almacenamiento* o la suya) | Purgar ejecuciones antiguas, subir la cuota o activar la purga por cuota; el usuario ve su uso en *Mi espacio* |
| Lanzar ejecución → 429 | Más de `UBW_MAX_QUEUED_PER_USER` en cola o en curso | Esperar o cancelar alguna |
| El progreso no se actualiza en vivo | Un proxy almacena la respuesta SSE | `proxy_buffering off` en nginx (ver despliegue); la UI cae a sondeo cada 2 s |
| Explorador: 502 «No se pudo consultar la base de datos» | Conexión no permitida, caída o credenciales | El código (`not_allowed`, `connection_failed`…) indica la causa; prueba la conexión |
| Documentación: el sitio HTML da 404 tras un rato | Su enlace firmado caducó (inactividad de la sesión) | Recarga el detalle de la ejecución |
| Comparación: «El schema «x» no existe en el origen/destino» | Nombre mal escrito o de otro motor (en MySQL es la base de datos) | Copia el nombre del explorador |
| Volcado: `dump_partial` | Una tabla falló o una constraint no se reactivó | Revisa el resultado por tabla |
| Volcado: «attempt to write a readonly database» (SQLite) | El fichero no es del usuario de la aplicación | Dale permisos de escritura al usuario `app` |
| 429 «Demasiadas peticiones» | Se superó un límite de `UBW_RATE_LIMIT_*` (por sesión, por IP sin sesión, login o subidas) | Esperar los segundos de `Retry-After`; si afecta a muchos usuarios a la vez, revisar `UBW_FORWARDED_ALLOW_IPS` (sin él todos comparten la IP del proxy) o subir el límite (*Administración → Sesiones* o la variable) |
| Login: 429 aunque la contraseña sea buena | Más de `UBW_RATE_LIMIT_LOGIN_FAILURES` fallos desde esa IP en 15 min | Esperar o reiniciar `web` (los contadores son en memoria) |
| Tras actualizar a 1.0 todos tienen que volver a entrar | Las cookies pasan a `__Host-ubw_session`/`__Host-ubw_csrf` | Esperado una vez |
| «Esa contraseña es demasiado común» | Está en la lista de contraseñas comunes (ASVS 2.1.7) | Elegir otra, mejor una frase |
| `/metrics` da 404 / 401 | Sin secret `ubw_metrics_token` / sin `Authorization: Bearer` correcto | Ver *Logs y métricas* en el despliegue |
| `restore`: «hay un worker en marcha» | La aplicación sigue arrancada | `docker compose stop` y `docker compose run --rm --no-deps …` |
| `restore`: «… está dañado» | La copia no coincide con su `manifest.json` | Usar otra copia; no restaurar una incompleta |
| Para dar soporte, ¿qué petición falló? | — | La «Referencia» del error es el `request_id`: búscalo en `docker compose logs web` |
| Carga: 413 al subir un fichero | Supera el tamaño máximo (*Administración → Almacenamiento*) o el límite del proxy. Con 50 MB, un CSV de 1 000 000 de filas no suele caber | Súbelo como `.csv.gz` o Parquet (de 2 a 3 veces menos), divide el fichero o sube ambos límites (`client_max_body_size`); ver [Ficheros grandes en la carga](deployment.md#ficheros-grandes-en-la-carga) |
| Carga o plantilla: 411 al subir | El cliente no envía `Content-Length` (la app rechaza la subida solo con las cabeceras, desde la 1.10.1) | Desde la SPA no ocurre; en un cliente propio de la API, envía el tamaño o no uses *chunked* |
| Carga: 415/422 al subir | Extensión distinta de `.csv`, `.csv.gz`, `.xlsx` o `.parquet` (un `.gz` cualquiera no vale: `.csv.gz`), contenido que no corresponde, Excel con macros o Parquet con columnas anidadas | Guarda el fichero como CSV (o `.csv.gz`), `.xlsx` sin macros o Parquet con columnas simples |
| Carga: 422 «descomprimido pasa de N MB» | El `.csv.gz` o el Parquet ocupan leídos más que el tamaño descomprimido máximo (*Administración → Almacenamiento*) | Divide el fichero o sube ese límite |
| Carga: `invalid_file` | Codificación, separador u hoja incorrectos, o más filas que las máximas (*Administración → Almacenamiento*) | Fija separador y codificación en el formulario o divide el fichero |
| Carga: `preview_changed` | Cambiaron la tabla, el mapeo o las filas afectadas desde la vista previa | Repite la vista previa |
| Carga: `bulk_partial` | Falló una partición de una carga paralela; las demás quedaron confirmadas | Revisa las particiones y corrige el destino |
| Migración: 403 al aplicar | Sin «Aplicar DDL» o sin ser propietario | Un admin da a su rol el permiso; aplica el propietario |
| Migración: «El origen ha cambiado desde el plan» | Cambió el schema origen tras planificar | Planifica de nuevo |
| Carga cancelada sin filas en el destino | Sin plan paralelo la carga va en una sola transacción: cancelarla la deshace entera | Es lo esperado; vuelve a lanzarla desde una vista previa nueva |
| Plan de migración o vista previa del volcado: `invalid_params` «… casa con el filtro de tablas» | Ningún objeto del schema casa con los patrones de *Incluir*/*Excluir* | Pulsa **Probar patrones** y corrígelos |
| Migración: `apply_partial` | Falló una sentencia; las anteriores quedaron aplicadas | Lee el informe y corrige el destino a mano |
| Comparación: el visor da 413 | El diff supera 20 MB | Descarga los informes |
| Documentación Markdown fallida con `invalid_trace_map` | El mapa de trazabilidad elegido no es válido, se borró o cambió entre el encolado y el inicio | Lee los errores del mensaje, corrige el mapa y súbelo de nuevo |
| Documentación Markdown fallida con `invalid_previous` | La documentación anterior con la que comparar ya no es válida (p. ej. purgada antes de empezar) | Elige otra anterior o lanza sin comparar |
| ZIP de una documentación Markdown con la cabecera `X-UBW-Warning` | Falta `mermaid.min.js` en el servidor (`UBW_MERMAID_JS`; la imagen oficial lo trae) | Usa la imagen oficial o apunta `UBW_MERMAID_JS` a un `mermaid.min.js`; sin él, el sitio carga Mermaid de Internet |
| Ejecución fallida con `graphviz_missing` | Falta Graphviz en el servidor | Usa la imagen oficial o instala `graphviz` |
| Ejecución fallida con `graphviz_failed`, o un diagrama con «No se pudo generar el diagrama» | `dot` terminó con error en un diagrama (GAPS G39). Desde util_bbdd 4.1.0 ese diagrama queda con un aviso y el documento sigue; la imagen oficial además repite sin aristas ortogonales los diagramas que abortan Graphviz | Desmarca «Relaciones en ángulo recto» en el formulario, reduce la profundidad o desactiva los diagramas; fuera de la imagen oficial, instala `docker/dot-wrapper.sh` como `dot` |
| Explorador: el schema tarda en abrirse | Primera lectura de un schema grande | Espera (hasta `UBW_METADATA_TIMEOUT_SECONDS`); después va desde la caché |
| Una tabla nueva no aparece | El árbol viene de la caché | **Refrescar** |
| SQL libre: 403 | Sin permiso «Ejecutar SQL libre» o sin rol editor | Un admin da a su rol el permiso (*Roles*) |
| SQL libre: 409 | La conexión no es «Solo lectura» | Marca la conexión como solo lectura |
| SQL libre: 422 «Solo se admiten consultas SELECT» | La consulta escribe o tiene varias sentencias | Una única consulta de lectura |
| Oracle: ORA-01466 en SQL libre | Tabla creada hace unos segundos (transacción de solo lectura) | Reintentar pasados unos segundos |
| Aviso «No se ha podido guardar el tema» y vuelve el tema anterior | Falló `PATCH /api/v1/auth/me/preferences` (sesión caducada, token CSRF, 429 o red) | Recarga la página (o vuelve a iniciar sesión) y elige el tema otra vez |
| `/api/docs` da 404 | Desactivado en producción | `UBW_ENVIRONMENT=development` (compose dev) |
| Aviso `StarletteDeprecationWarning … httpx2` en pytest | Starlette 1.x depreca `httpx` en `TestClient` | Informativo; seguimiento en la deuda técnica |

## Logs

- API y worker escriben una línea JSON por evento: `docker compose logs -f web worker`.
- Cada ejecución (Fase 3) tiene su `logs/run.log` dentro de su carpeta del workspace.
