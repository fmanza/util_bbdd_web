# REQUEST

## Session metadata
- id: 2026-12-15-plan-pendientes
- fecha: 2026-12-15
- rama: `perf/excel-recuentos` (PR #65 abierto); la implementación irá en ramas propias por bloque y repositorio
- skill: plan de pendientes (tech_debt + new_feature + version_closure según el bloque)
- fase solicitada: PLAN + AUDIT_PLAN
- repositorios: util_bbdd_web y util_bbdd (este último en solo lectura durante el PLAN)

## Solicitud original saneada
1. «Revisa los dos proyectos y las conversaciones buscando deuda o tareas no ejecutadas.»
2. «Sí, ponla al día» (documentación de estado y memoria; hecho, sin commit).
3. «PLAN y AUDIT_PLAN de lo pendiente.»

## Inventario de partida (verificado el 2026-12-15)
- Web: PR #65 (3.1.0) abierto; comprobaciones de la 3.1.0 sin hacer; pin de util_bbdd en 8.0.0 con la 8.0.1 publicada;
  instancia local en 3.0.1.
- util_bbdd: G74 y recuento de Oracle con PK simple (ola 13); UPDATE paralelo de SQL Server con OPENJSON sin medir;
  TLS de Oracle sin verificar (D14-8); `query_timeout`/`lock_timeout` de MySQL/MariaDB fuera de 8.0 (D14-4); fallos de
  entorno del banco (HSQLDB sin JVM, MariaDB sin override TLS); G7; issue ORA-03106 sin publicar; S-1 aparcado.
- ROADMAP de la web: seis mejoras opcionales sin empezar.
