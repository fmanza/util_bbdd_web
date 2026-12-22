# ADR-017 — Límites de tiempo de las ejecuciones

- **Estado**: Aceptado
- **Fecha**: 2026-11-30
- **Completa**: [ADR-002](ADR-002-ejecucion-de-jobs.md) (worker y subprocesos)
- **Ampliado por**: [ADR-018](ADR-018-ajustes-administrables-y-memoria-por-job.md) (capacidad, memoria por ejecución y explorador en la misma pantalla)
- **Sesión**: `.ai/sessions/2026-11-29-ejecuciones-resultados` (entrega E2)

## Contexto

Todas las ejecuciones compartían un único límite, `UBW_JOB_TIMEOUT_SECONDS` (1 h por defecto), contado desde que
arranca el subproceso. Un **grafo de relaciones** de un schema grande (3 300+ imágenes) lo superaba: util_bbdd genera
los grafos de las tablas una tras otra (`generate_all_tables_graphs_ext`), y la ejecución fallaba con «Superó el tiempo
máximo (3600 s)» sin explicar qué hacer. Documentar o comparar schemas de 600 tablas se acercaba al mismo límite.

Además, `docker-compose.yml` no pasaba `UBW_JOB_TIMEOUT_SECONDS` a los contenedores: cambiarlo exigía editar el
compose.

Se valoraron: subir el límite global (alarga también las operaciones cortas), un límite por operación, un límite por
inactividad, y paralelizar o filtrar los grafos (exige cambios en util_bbdd: huecos G60 y G61).

## Decisión

1. **Límite por operación** (`app/domain/runs/limits.py`, `job_timeout`): manda `UBW_JOB_TIMEOUT_OVERRIDES` (JSON
   `{"operación": segundos}`, de 1 s a 7 días); si no, el del catálogo (`OperationSpec.timeout_seconds`: **6 h** para
   `documentation`, `relationship_graph` y `compare`, que recorren todo un schema, y desde la 3.3.0 para `dump_apply` y
   `bulk_apply`, que escalan con el número de filas); si no, `UBW_JOB_TIMEOUT_SECONDS`.
2. **Límite por inactividad** (`idle_timeout`): las operaciones que avisan objeto a objeto (`OperationSpec.idle_timeout`;
   hoy solo `relationship_graph`, que avisa tabla a tabla) se detienen si pasan `UBW_JOB_IDLE_TIMEOUT_SECONDS` (30 min
   por defecto; `0` lo desactiva) sin cambiar su progreso. El worker compara en memoria fase, mensaje y porcentaje del
   run en cada vuelta: sin columna ni migración. Documentación y comparación no lo tienen: tienen fases largas sin
   avisos (Word, informes) y un falso positivo mataría trabajo válido. Las escrituras (`migrate_apply`, `dump_apply`,
   `bulk_apply`) tampoco: solo paran entre pasos (ADR-008/009/010).
3. **Resultado parcial**: al cortar por tiempo, `finalize_run` registra los ficheros que ya hay en la carpeta (también
   antes de este ADR); el motivo (`jobs.timeout_after`, `jobs.idle_timeout`) dice la duración legible, el último
   progreso, que los ficheros se conservan y qué hacer. Códigos: `job_timeout` y `job_idle_timeout`.
4. **Visibilidad**: `GET /operations` devuelve `timeout_seconds` e `idle_timeout_seconds` por operación, y «Lanzar
   ejecución» los muestra («Tiempo máximo: 6 h; se detiene si pasa 30 min sin avanzar»).
5. **Configuración desde la web** (como ADR-012): *Administración → Límites de las ejecuciones* (permiso `runs.admin`,
   `GET`/`PATCH /api/v1/admin/run-limits`) fija el límite general, la inactividad y el de cada operación, en
   `app_settings` (`job_timeout_seconds`, `job_idle_timeout_seconds`, `job_timeout_overrides`). Las variables son el
   valor por defecto; lo que fija el admin manda (`limit_settings.effective_limits`). Precedencia de una operación:
   admin > `UBW_JOB_TIMEOUT_OVERRIDES` > catálogo > límite general (admin > variable). Rango en la web: de 1 min a 7
   días; inactividad hasta 24 h. El worker relee los límites cada 10 s; el catálogo, en cada petición. Cada cambio se
   audita (`run.limits_update`) solo con lo que fija el admin, no con lo que heredan las operaciones.
6. **Variables**: `docker-compose.yml` pasa las tres a `web` y `worker`, con valores por defecto
   (`UBW_JOB_TIMEOUT_OVERRIDES` vacía = `{}`).

## Consecuencias

- Un grafo de 3 300 imágenes tiene 6 h; si aun así no basta, el administrador sube su límite sin tocar el resto. Un
  grafo colgado (sin avanzar) cae en 30 min en lugar de ocupar un hueco del worker 6 h.
- Una ejecución larga ocupa uno de los `UBW_WORKER_CONCURRENCY` huecos durante más tiempo: con concurrencia 2 y dos
  grafos grandes, el resto de ejecuciones espera en la cola.
- Las ejecuciones anteriores siguen mostrando su motivo antiguo (`jobs.timeout`, en segundos).
- Pendiente en util_bbdd: filtrar (G60) y paralelizar (G61) los grafos (entrega E6).

## Enmienda (2026-12-17): G60 y G61 resueltos

El pendiente de las consecuencias se resolvió en util_bbdd 6.0.0 y la web 2.8.0 (entrega E6): el grafo de relaciones
admite «Incluir/Excluir» con «Probar patrones» (G60) y util_bbdd genera los grafos de todas las tablas por tandas en
paralelo (G61). El número de procesos de Graphviz simultáneos se configura con `UBW_GRAPH_WORKERS` (2 por defecto,
de 1 a 16).
