# PLAN — util_bbdd 8.0.0 en la web (W-16.0 y W-16.1)

- Sesión: `2026-12-15-util-bbdd-8` · skill: `new_feature` (ola 14, entrega C, primera mitad)
- Origen: `docs/plan/UTIL_BBDD_GAPS_PLAN.md` § Grupo 14 y `.ai/sessions/2026-12-12-parametros-readiness/PLAN.md`
  (§3.2, §3.4, §5 Entrega C; decisiones D16-1 a D16-5 ya aprobadas).
- Alcance pedido: **W-16.0 + W-16.1** — la web queda funcionando con util_bbdd 8.0.0 y las conexiones guardadas
  convertidas. W-16.2 (formulario por grupos), W-16.3 (readiness localizado) y W-16.4 (docs) quedan fuera, igual que
  `release: v3.0.0`, que va tras W-16.4.
- Rama: `feat/util-bbdd-8` desde `origin/develop` (`fb15457`, web 2.15.0). Un commit por fase; sin push salvo petición.

## 1. Qué rompe 8.0.0 en la web (verificado en `src/util_bbdd` de v8.0.0)

| Punto | 7.2.1 (lo que usa la web) | 8.0.0 | Dónde |
|---|---|---|---|
| Catálogo de parámetros | `get_db_type_info_static()["connection_params"]` (`required`, `optional[]`, `description` en español) | `get_connection_spec(db_type, locale=)` → `groups`, `params` (`group`, `level`, `type` ∈ `str/int/float/bool/enum/dict`, `options` con etiqueta, `unit`, `min`/`max`, `kind`, `label`, `help`), `rules` | `integrations/util_bbdd/catalog.py` |
| Clase de parámetro | `ConnectionParamsManager.param_kinds` | Igual, ahora sale del `kind` del spec | `catalog.py` (se usa `spec.kind` directamente) |
| Nombres | `dbname`, `sslmode`, `ssl_*`, `login_timeout`, `sql_server_driver`, `driver_name`, `encryption`, `trust_cert`, `protocol`, `oracle_thick_mode`, `max_lifetime`, `database` de Oracle, `timeout` de SQLite… | Vocabulario común; un nombre viejo → `InvalidArgumentError` `CONNECTION_PARAM_RENAMED`/`_REMOVED`/`_UNKNOWN` (es `ValueError`) | `connections.params` guardados, `with_timeouts` (`login_timeout`), tests, e2e |
| Readiness | `report.error` (tipo de la excepción) | `report.error_code` + `error_params` (`error` ya no existe) | `integrations/util_bbdd/probe.py` |
| `KNOWN_PARAMS` | Lista fija en la web con test de deriva | Sobra: el spec es la única fuente | `catalog.py` y su test |

Dependencias de util_bbdd: idénticas a 7.2.1 (solo cambia la versión en su `pyproject.toml`), así que `exclude-newer`
no se toca.

## 2. W-16.0 — `chore(backend)!: util_bbdd 8.0.0`

Objetivo: compila y pasa la suite con 8.0.0 **sin** cambiar aún el contrato HTTP de `/engines`.

- `backend/pyproject.toml`: pin `==8.0.0`, URL del wheel `v8.0.0`, comentario; `uv lock` (hash nuevo en `uv.lock`).
- `catalog.py`:
  - `_params()` sobre `get_connection_spec(db_type, locale="es")`; `ParamSpec` mapea el tipo 8.0 al de la web
    (`str`/`enum` → `string`, `int` → `integer`, `float`, `bool` → `boolean`, `dict` → `object`) y `options` a los
    `value`; `description` = `help` en español (el contrato sigue igual en esta fase).
  - `kind` desde el spec (fuera `_param_kinds`); un `kind` desconocido sigue fallando cerrado (`blocked`).
  - Fuera `KNOWN_PARAMS`; su test pasa a comprobar que todo parámetro del spec tiene un `kind` que la web conoce.
- `domain/connections/params.py`: `with_timeouts` de SQL Server usa `connect_timeout`.
- `probe.py`: `detail` = `report.error_code` (estable, sin datos del servidor).
- Tests que usan nombres viejos (`test_connections.py`, `test_connections_domain.py`, `test_explorer.py`,
  `test_documentation_units.py`, `test_classify.py`, `tests/integration/test_bench_engines.py`) a los nuevos.
- Sin migración de datos todavía: **W-16.0 y W-16.1 se entregan juntas** (no se despliega W-16.0 sola: las conexiones
  con nombres viejos darían `CONNECTION_PARAM_RENAMED` al probarlas).

## 3. W-16.1 — `feat(backend)!: parámetros de conexión con el vocabulario de util_bbdd 8`

### 3.1 Migración Alembic `0018_conn_params_util_bbdd_8`

- Convierte `connections.params` (JSON sin secretos; la contraseña va aparte cifrada y no se toca) con una **copia
  congelada** del mapa y de la lógica de `util_bbdd.connection.migrate_params` 8.0.0 (`RENAMED`, `REMOVED`, TLS por
  motor según el comportamiento efectivo de 7.2.1, destino de Oracle por precedencia, `oracle_thick_mode` →
  `thin`/`thick`). La migración **no importa util_bbdd** (ADR-006).
- Por conexión cambiada: `UPDATE` de `params`; al final, un log con recuentos por motor y por nombre (renombrados,
  descartados, notas `CONNECTION_PARAM_CONFLICT`/`_SUPERSEDED`/`TLS_VALIDATION_DRIVER_DEFINED`), **sin valores** ni
  nombres de conexión. Una fila en `audit_log` como evento de sistema (`actor_user_id` nulo,
  `actor_name="system"`) con los mismos recuentos, si el esquema de `audit_log` lo admite sin cambios
  (**PENDIENTE DE VERIFICAR** al implementar; si no, solo el log).
- Idempotente: una conexión ya en 8.0 no cambia (igual que `migrate_conn_params`).
- `downgrade`: renombrados inversos y TLS al nombre de 7.x que daba el mismo efecto (PostgreSQL `tls_mode` →
  `sslmode`; Oracle `verify-full`/`disable` → `protocol` `tcps`/`tcp`; SQL Server `disable`/`prefer`/`require`/
  `verify-full` → `encryption` `off`/`optional`/`mandatory`+`trust_cert`/`mandatory`; MySQL/MariaDB → `ssl_verify_*`).
  Los descartados no vuelven. Solo para volver a la imagen con 7.2.1.

### 3.2 Contrato de `/engines` (incompatible, D16-5)

- `GET /engines/{db_type}` con textos en el idioma del usuario (sesión → `Accept-Language`, como el resto, ADR-015):
  - `groups[]`: `{code, label}` en orden.
  - `params[]`: `name`, `group`, `level`, `type` (vocabulario de la web, §2), `required`, `default`,
    `options: [{value, label}] | null`, `unit`, `min`, `max`, `kind`, `label`, `help` (sustituye a `description`).
  - `rules[]`: `{kind, params, when, values}`.
- `catalog.engine_detail(db_type, locale)` cacheado por motor e idioma.
- `validate_params` añade `min`/`max` y `enum` (código `connections.param_range`, textos es/en); las reglas
  (`one_of`, `requires`, `applies_when`) las sigue aplicando util_bbdd en `build_params` (`spec.check`), cuyo
  `InvalidArgumentError` ya se traduce a 422.
- Un nombre viejo en `POST/PATCH /connections` (pestaña abierta durante el despliegue) → 422 con
  `connections.param_renamed` («`sslmode` ahora se llama `tls_mode`») usando `renamed_to`/`is_removed` de util_bbdd
  a través de la capa anticorrupción.
- `scripts/export_openapi.py` + `npm run gen:api` en el mismo commit.

### 3.3 Frontend mínimo (para que el formulario siga funcionando hasta W-16.2)

- `ConnectionFormPage.tsx`: etiqueta = `param.label` (con el nombre técnico como ayuda), ayuda = `param.help`,
  `Select` con `options[].label`.
- `connectionSchema.ts`: fuera la lista `PRIMARY`; visibles por defecto los `required` y los de `level: "basic"`.
- `useConnections.ts`: sin cambios (`database`/`service_name`/`sid` siguen existiendo).
- Fixtures (`test/fixtures.ts`), `engines.test.tsx`, `connections.test.tsx` y e2e (`connections.spec.ts`:
  `sslmode` → `tls_mode`).
- Grupos plegables, `one_of` como selector, `applies_when` y unidades: **W-16.2**.

## 4. Tests

| Fase | Test | Fichero |
|---|---|---|
| W-16.0 | Todo parámetro del spec tiene `kind` conocido; tipos mapeados; `with_timeouts` SQL Server; readiness con `error_code` | `tests/unit/test_catalog*.py`, `test_connections_domain.py`, `test_probe*.py` |
| W-16.1 | Migración: por motor, renombrados, descartados, TLS (todas las combinaciones de `migrate_params`), Oracle por precedencia, conexiones ya en 8.0 sin cambios, downgrade, sin valores en el log | `tests/unit/test_migrations.py` |
| W-16.1 | **Mapa congelado = `migrate_conn_params`**: un corpus por motor (cada nombre viejo, combinaciones TLS y conflictos viejo+nuevo) da los mismos `params` con la migración que con util_bbdd 8.0.0 | `tests/unit/test_migrations.py` |
| W-16.1 | `/engines` es/en (grupos, etiquetas, opciones, unidades, reglas); 422 con nombre viejo y con valor fuera de rango; alta/edición/prueba con nombres nuevos | `tests/api/test_engines.py`, `test_connections.py` |
| W-16.1 | Formulario con `label`/`help` y opciones etiquetadas; básicos visibles | `connections.test.tsx`, `engines.test.tsx` |
| Ambas | Banco: prueba de conexión y readiness en los 5 motores con parámetros migrados (TLS incluido donde el banco lo tiene) | `tests/integration/test_bench_engines.py` |

Y los «Comandos de desarrollo» completos de SHARED: ruff, mypy, pytest, `export_openapi.py --check`, frontend
(format, lint, typecheck, test, build) y `zensical build --strict`.

---

# AUDIT_PLAN

## Riesgos

- **Conexiones guardadas**: un parámetro retirado que se usaba (`options` de PostgreSQL con `search_path`,
  `target_session_attrs`) deja de aplicarse. Decisión D16-3 ya tomada (descartar); el log y `audit_log` dicen cuántas
  conexiones y qué nombres, sin valores. El usuario lo ve al editar la conexión (el campo ya no está).
- **TLS**: la traducción reproduce el efecto real de 7.2.1 (nunca rebaja ni sube en silencio). El riesgo es que la
  copia congelada diverja de util_bbdd: lo cubre el test de comparación con un corpus exhaustivo de combinaciones.
- **Despliegue parcial**: W-16.0 sin W-16.1 rompe las conexiones con nombres viejos → se integran juntas en la misma
  rama y no se libera nada hasta 3.0.0.
- **Contrato**: `/engines` cambia de forma (`description` → `label`/`help`, `options` con etiqueta); solo lo consume la
  SPA del mismo despliegue. Una pestaña abierta enviaría nombres viejos → 422 con el nombre nuevo, sin pérdida.
- **Copias de seguridad**: restaurar una copia anterior trae `config.db` en la revisión 0017; el arranque aplica
  `alembic upgrade head` y la migración la convierte (se comprueba en el test de migración partiendo de 0017).
- **Secretos**: la migración solo lee y escribe `params` (sin contraseña); los logs no llevan valores (rutas de
  certificados incluidas).

## Reglas no negociables

- R1 (no modificar util_bbdd): solo se consume 8.0.0. R2 (no inventar APIs): firmas verificadas en el tag v8.0.0.
- R3 (ACL): `catalog.py` y `connections`→`integrations` son los únicos que importan util_bbdd; la migración no.
- R5 (secretos): sin cambios en cifrado; sin valores en logs ni `audit_log`.
- R7 (contrato primero): OpenAPI + `gen:api` en el commit de W-16.1.

## Decisiones para el usuario

Ninguna nueva: D16-3 (descartar retirados), D16-4 (TLS unificado) y D16-5 (API 3.0.0, textos según idioma) están
aprobadas desde el 2026-12-12. Lo único que se fija aquí: tipos del contrato con el vocabulario de la web
(`string`/`integer`/…, `enum` como `string` con `options`), para no mover el frontend dos veces.

## Veredicto de AUDIT_PLAN

**GO** para W-16.0 + W-16.1 en `feat/util-bbdd-8`, tras aprobación.

---

# PLAN — W-16.2 `feat(frontend): formulario de conexión por grupos` (añadido el 2026-12-15)

Pedido: «Seguir con W-16.2» tras W-16.0/W-16.1. Alcance del plan de ola (§3.4 de `2026-12-12-parametros-readiness`).
Solo frontend: el contrato de `/engines` ya trae `groups`, `level`, `unit` y `rules` (W-16.1); sin cambios de API.

Reglas reales de util_bbdd 8.0.0 (verificadas con `get_connection_spec`): Oracle `one_of(dsn, service_name, sid)`,
`requires(oracle_client_path | oracle_client_mode=thick)`, `applies_when(tls_mode, values=[verify-ca] |
oracle_client_mode=thin)`; MySQL `requires(tls_ca | tls_mode=verify-full)`. Unidades: `s`, `connections`, `count`.

- **Grupos**: un `Fieldset` por grupo en el orden de `groups` (título de util_bbdd; `pool` se titula «Rendimiento
  (carga y volcado en paralelo)»). Básicos visibles; avanzados en un acordeón «Opciones avanzadas (n)» dentro de su
  grupo. La contraseña va en el grupo `auth`.
- **`one_of`**: `SegmentedControl` con las etiquetas de los parámetros (Oracle: DSN / Nombre de servicio / SID); solo
  se muestra y se envía el elegido. Elección inicial: el que tiene valor; si ninguno, el primero de clase `plain`.
- **`applies_when`**: sin `values`, el campo se oculta y no se envía si no se cumple `when`; con `values`, esas
  opciones desaparecen del selector y Zod rechaza el valor.
- **`requires`**: Zod marca obligatorios los `params` cuando se cumple `when` («obligatorio con …»).
- Condición `when`: valor efectivo (el escrito o, si está vacío, `default`), igual, en lista o `*` (cualquier valor),
  como `ParamRule` de util_bbdd. util_bbdd vuelve a validar al guardar (`build_params`), así que el cliente solo
  adelanta el error.
- **Unidades**: sufijo en el campo (`s`, `conex.`) y «En segundos.» en la ayuda.

Tests: Oracle con los tres modos (solo se envía el elegido), `requires` de Oracle thick y MySQL `verify-full`,
`applies_when` con `values` (Oracle thick sin `verify-ca`), grupos y acordeón por grupo, unidad visible, es/en.
Riesgo: bajo (solo presentación y validación previa; el servidor sigue siendo la autoridad). AUDIT_PLAN: **GO**.

---

# PLAN — W-16.3 `feat: readiness en el idioma del usuario, por categorías y propósito` (añadido el 2026-12-15)

Pedido: «Seguir con W-16.3». API de util_bbdd 8.0.0 verificada: `get_engine_readiness(*, locale, purpose)`;
`AdvisoryFinding` con `code`, `check`, `category`, `purposes`; `EngineReadinessReport.error_code` (5 códigos
`READINESS_*`) y `error` (texto en `locale`, solo con el tipo de la excepción); `readiness_catalog(db_type, locale)`
→ `ReadinessCheckInfo(id, param, category, purposes, dynamic, privilege, min_version, what, why)`.

- **Backend**: `readiness_task` recibe el idioma de la petición; `ReadinessFindingOut` gana `code`, `check`,
  `category` y `purposes`; `ReadinessOut` gana `reason` (código `READINESS_*`) y `detail` pasa a ser el texto de
  util_bbdd en el idioma del usuario. Nuevo `GET /engines/{db_type}/readiness-checks` (sin conexión, cacheado por
  motor e idioma) con el catálogo.
- **Decisión**: el filtro «Para qué la usas» se aplica en el cliente sobre `purposes` (mismo informe, sin volver a
  conectar); la API no gana `purpose`. util_bbdd filtra igual (subconjunto por propósito).
- **Frontend**: informe agrupado por categoría (conexión, pool, servidor, sesión, privilegios, almacenamiento) con
  filtro Todo / Leer / Escribir / Cargar; ficha del motor con «Preparar la base de datos»: comprobaciones por
  categoría con qué y por qué, privilegio necesario, «necesita conexión» y propósitos.
- Contrato incompatible solo en campos añadidos y el significado de `detail` (3.0.0). OpenAPI + `gen:api`.

Tests: API en inglés con `Accept-Language: en` (recomendación y catálogo), campos nuevos, catálogo de un motor
desconocido → 404; UI agrupada, filtro de propósito, sección de la ficha. Banco: readiness real en los 5 motores
con categorías. Riesgo: bajo (solo lectura). AUDIT_PLAN: **GO**.

---

# PLAN — W-16.4 `docs: conexiones y preparación de la base de datos por motor` (añadido el 2026-12-15)

Pedido: «Seguir con W-16.4». Documentación de lo hecho en W-16.0 a W-16.3; sin código.

- `docs/guides/conexiones.md`: formulario por grupos, `one_of` de Oracle, reglas, unidades; notas por motor con los
  nombres de util_bbdd 8 (`tls_*`, `oracle_client_mode`, `odbc_driver`); nueva sección «Parámetros renombrados en la
  3.0.0» (migración 0018, tabla de renombrados y retirados, errores 422); readiness por categoría y propósito y
  «Preparar la base de datos».
- `docs/guides/deployment.md`: `oracle_client_mode = thick`, `driver`/`odbc_driver` (antes `oracle_thick_mode`,
  `sql_server_driver`, `driver_name`).
- Ayuda `docs/help/{es,en}/conexiones.md`: grupos, elección de destino en Oracle, readiness filtrado, preparar la BD.
- ADR-004: nota 3.0.0 — la migración 0018 solo reescribe `params`, nunca `secret_enc`; los secretos se reconocen por
  `kind == "secret"` del catálogo de util_bbdd.

Validación: `zensical build --strict` (sin pytest en paralelo; `uv sync --frozen` después). AUDIT_PLAN: **GO**.
