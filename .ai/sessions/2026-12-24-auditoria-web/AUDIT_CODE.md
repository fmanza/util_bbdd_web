# AUDIT_CODE: la web completa (3.18.2)

- **Fecha**: 2026-12-24. **Commit auditado**: `5b80068`. **Alcance**: backend, frontend, Docker y CI, en cinco revisiones
  paralelas; no es una lectura línea a línea de todo.
- **Veredicto de entonces**: RECHAZADO (1 crítico, 11 altos, 21 medios y 15 bajos).
- **Estado al 2026-12-25**: los 48 hallazgos están corregidos. Quedan los pendientes del final, que no son hallazgos.

## Crítico y altos

| # | Hallazgo | Corregido en |
|---|---|---|
| C-1 | Un CSV con más campos que la cabecera desplaza las columnas: se cargan o borran otras filas | 3.18.3, PR 87 |
| A-1 | Parquet: un entero mayor de 2^53 cambia de valor si hay nulos en su bloque | 3.18.3, PR 87 |
| A-2 | Parquet de pandas con índice: esa columna se carga como `NULL` | 3.18.3, PR 87 |
| A-3 | Un número de Excel hacia un `VARCHAR` hace fallar la vista previa | 3.18.3, PR 87 |
| A-4 | Un `.xlsx` con dos celdas extremas agota la memoria de la API | 3.18.3, PR 87 |
| A-5 | Una plantilla se descomprime antes de comprobar su tamaño | 3.18.4, PR 89 |
| A-6 | SQL Server: el guardián de solo lectura no cubre toda la gramática de T-SQL | 3.18.4, PR 89 |
| A-7 | Oracle: el `dsn` no se interpreta como lo hace el driver al comprobar los destinos permitidos | 3.18.4, PR 89 |
| A-8 | Cada ejecución abierta en vivo retiene una conexión a `config.db` | 3.18.4, PR 91 |
| A-9 | Si el worker reinicia en menos de 30 s, la ejecución queda «En curso» para siempre | 3.18.4, PR 90 |
| A-10 | Un `database is locked` puntual para el worker y corta los jobs en curso | 3.18.4, PR 90 |
| A-11 | Un campo numérico vacío guarda el último número escrito | 3.18.4, PR 91 |

## Medios

Todos en la 3.18.6 (PR @PR@) salvo M-2.

| # | Hallazgo | Arreglo |
|---|---|---|
| M-1 | Dos columnas del fichero hacia la misma de la tabla: gana la última | Error de la vista previa (`bulk._repeated_targets`, G108) |
| M-2 | Un Parquet de pandas con `Int64` y nulos no se puede cargar | Corregido en la 3.18.3 con A-1 y A-2 |
| M-3 | Una plantilla en UTF-16 elude los controles de contenido activo | Solo se admiten partes en UTF-8 |
| M-4 | SQL libre: comentarios ejecutables en MySQL y funciones con efectos en PostgreSQL | Comprobaciones propias (G107) |
| M-5 | Quien edita una conexión compartida puede enviar su contraseña a otro host | Cambiar el servidor exige escribirla |
| M-6 | El bloqueo de cuenta pierde intentos simultáneos | El contador se suma en la BD |
| M-7 | `run.log` muestra el host de conexiones privadas | Sin el texto de los avisos de las librerías |
| M-8 | La retención borra carpetas con la base bloqueada | Confirma tras cada ejecución |
| M-9 | Borrar un proyecto destruye el diario de constraints pendientes | No se puede borrar hasta restaurarlas |
| M-10 | La copia en caliente falla si se borra algo mientras copia | Lo borrado se omite, con aviso en el log |
| M-11 | Las confirmaciones escritas persisten al reabrir o cambiar de ejecución | Se borran |
| M-12 | Un fichero subido hereda la hoja, el separador y la codificación del anterior | Se reinician |
| M-13 | El aviso de vaciado da por exacto un recuento estimado | Dice que es una estimación |
| M-14 | El plan de migración envía opciones ocultas del motor anterior | No se envían |
| M-15 | Los tokens y avisos de un usuario se ven tras entrar otro en la misma pestaña | Se vacía la caché al entrar |
| M-16 | Si falla el cierre de sesión, aparece el login con la sesión abierta | Se avisa y no se sale |
| M-17 | Un fallo al refrescar el usuario desmonta la aplicación | Se conserva la página |
| M-18 | El propietario sin `connections.share` no puede editar su conexión compartida | Se admite si no cambia la visibilidad |
| M-19 | Salir de un proyecto no pide confirmación | La pide |
| M-20 | Los errores 413 y 502 del proxy salen sin explicación | Explicados, también 503 y 504 |
| M-21 | Borrar la última fila de la última página deja la tabla vacía | Muestra la página anterior |

## Bajos

Todos en la 3.18.6 (PR @PR@).

| # | Hallazgo | Arreglo |
|---|---|---|
| B-1 | Los errores de SQLAlchemy incluyen los parámetros | `hide_parameters=True` |
| B-2 | HSQLDB admite la contraseña en claro en la URL | Se rechaza |
| B-3 | Un id enorme da 500 | 404 |
| B-4 | La caché de metadatos puede quedar obsoleta (era una hipótesis; confirmada con una prueba) | No se guarda si la conexión cambió |
| B-5 | Algunos errores del motor muestran el valor de la fila | Enmascarado en los informes de migración |
| B-6 | Borrar la vista previa anula el bloqueo de una sola escritura por destino | No se borra mientras otra ejecución parte de ella |
| B-7 | «Relanzar» en una vista previa de carga siempre falla | Ya no se ofrece |
| B-8 | Los tipos elegidos se pierden al cambiar de pestaña | Se conservan |
| B-9 | No se pueden combinar «Paralelo» y «Desactivar índices» | Se pueden: solo lo impedía la interfaz |
| B-10 | Las listas no se refrescan tras relanzar o purgar | Se refrescan |
| B-11 | Cancelar una restauración de constraints no pide confirmación | La pide |
| B-12 | El mínimo de contraseña está fijo en 12 | El de la política vigente (`password_min_length` en `me`) |
| B-13 | El límite de filas del SQL no se valida | De 1 a 10 000 |
| B-14 | Todas las páginas tienen el mismo título (WCAG 2.4.2) | Uno por página |
| B-15 | Compose no pasa `UBW_RATE_LIMIT_ENABLED` | La pasa |

## Pendiente

- Probar contra servidores reales: SQL Server y Oracle (A-6 y A-7), MySQL y PostgreSQL (M-4). Las comprobaciones se han
  probado sobre el SQL y el `dsn`, sin conectar.
- Un texto sin cerrar en el SQL libre lanza `TokenError` de sqlglot, sin mensaje propio (G106).
- El guardián no conoce las funciones propias de cada base: ahí protegen los permisos del usuario de la conexión.
- No se revisaron las migraciones de Alembic, los lectores de pantalla ni el contraste de color.
