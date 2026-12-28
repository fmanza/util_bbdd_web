# Volcado de datos

Guía de uso del volcado de datos (desde la 0.9.0, Fase 8). Copia **filas** de una conexión del proyecto a otra con
`DumpOrchestrator` de util_bbdd: mismo motor o distinto. Las **tablas destino deben existir** (créalas antes, p. ej.
con la [migración DDL](migracion.md)). Diseño de seguridad: [ADR-009](../adr/ADR-009-volcado-de-datos.md).

## 1. Vista previa (modo seco)

En *Ejecuciones*, **Lanzar ejecución → Volcado de datos: vista previa** (rol editor; grupo *Mover a otra base de
datos* de la lista de operaciones). No escribe nada.

| Campo | Efecto |
|---|---|
| Conexión y schema origen / destino | De dónde se leen y dónde se escriben las filas |
| Filtro de tablas | Elige **Todas**, **Lista exacta** o **Patrones** (al cambiar de modo se vacían los campos del otro). **Tablas (lista exacta)**, separadas por comas (sin distinguir mayúsculas; avisa si alguna no existe), **o** desde la 1.19.0 **Incluir** y **Excluir** (patrones, como en la [documentación](documentacion.md#filtro-de-tablas)), no las dos cosas; vacío = todas las del origen. **Probar patrones** aplica los patrones a las tablas del origen antes de lanzar |
| Carga y errores: carga | **Vaciar el destino antes de cargar** (desactivado: las filas se **añaden**) y ajustar secuencias de PK. Con el vaciado marcado, el pie de la ventana avisa «Se vaciarán las tablas destino antes de cargar» |
| Carga y errores: lectura del origen | Desde la 3.14.0 (`read_consistency`, util_bbdd 9.10.0). **Cada tabla en su momento** (por defecto, como antes) o **todas las tablas en el mismo momento**: lectura consistente, ver [Lectura consistente](#lectura-consistente) |
| Carga y errores: errores | Filas que el destino no admite: **fallar la tabla** o **apartarlas** a `rechazos.csv`; los rechazos máximos por tabla solo aparecen con «apartar» (vacío = sin límite) |
| Carga y errores: idioma | Idioma de los informes Excel: el del volcado (desde la 1.24.0) y el de la vista previa (desde la 3.17.0): *Español* (por defecto) o *English*; cambia los nombres de hoja y los textos. Los avisos en pantalla salen en el idioma de la interfaz (desde la 3.18.0; los de vistas previas anteriores, en español) |
| Rendimiento (en *Opciones avanzadas*, plegadas) | Filas por lote (100–100 000, 5 000 por defecto), tablas en paralelo (1–4) e índices durante la carga: no tocarlos, desactivar y reconstruir los secundarios no únicos, o también los únicos y PK/UNIQUE con sus FK (desde la 3.3.0; exige vaciar el destino y «Fallar la tabla», y la unicidad no se comprueba hasta reconstruirlos: solo para datos ya validados). Desde la 3.3.0, rangos de PK en paralelo (`auto`: util_bbdd decide por motor destino y filas; hoy solo parte hacia SQL Server tablas de 3,5 M de filas o más) y confirmar cada N lotes (acota undo/log; un fallo a mitad deja confirmados los lotes anteriores de esa tabla). Desde la 3.3.0, recuento de filas exacto (`COUNT(*)`) o estimado con las estadísticas del motor (`row_count="estimate"`, util_bbdd 9.1.0: `pg_class.reltuples`, `ALL_TABLES.NUM_ROWS`, `sys.partitions`, `information_schema.TABLES`); las tablas sin estadísticas se cuentan y las estimadas se muestran con «≈». La copia en el servidor (`server_side_copy`; desactivada por defecto): copia cada tabla dentro del servidor si util_bbdd comprueba que los dos lados son el mismo; si no, va por la vía normal y el resultado dice por qué. Disponible desde la 3.10.0; en la 3.9.0 estuvo bloqueada porque con bases distintas podía vaciar el destino. Desde la 3.3.0, MiB máximos por lote (`max_chunk_mb`, 1–1024: lotes más pequeños en tablas con LOB grandes) |
| Datos y tipos (en *Opciones avanzadas*, desde la 3.3.0) | Comprobar tipos (`type_check`: avisar en la vista previa, fallar antes de escribir o no comprobar), medir el texto del origen (`profile_data`), fechas con zona horaria (`timezone_policy`), cadenas vacías hacia Oracle (`empty_string_policy`), `NaN` en números (`nan_policy`), fechas cero de MariaDB/MySQL (`zero_date_policy`), columnas de tipo no legible (`unsupported_columns`) y columnas `BFILE` de Oracle (`bfile_mode`). Los valores por defecto dejan los datos como antes. Las que dependen del motor solo aparecen (y solo se envían) con ese motor de origen o destino. Con «fallar antes de escribir», un aviso de tipos hace fallar la ejecución con el número de avisos |

El detalle muestra el **orden de carga** por claves foráneas (las tablas en ciclos van al final), las filas en origen y
destino y, por tabla, columnas que no se copian, columnas obligatorias del destino que el origen no tiene y FK a tablas
fuera del volcado (con patrones, también los patrones usados). Desde la 2.6.0 la lista se pagina (25 por página), se
busca y se ordena por columna; los contadores de arriba (**Tablas**, **Con incidencias**, **Sin tabla destino**, **En
ciclo**, **Con filas en destino**) filtran la lista, y con más de 50 tablas empieza filtrada por **Con incidencias**.
**CSV de lo filtrado** y **CSV de todo** descargan el informe de la vista previa (UTF-8, separador `;` en español y
`,` en inglés). Los avisos nombran como mucho 10 tablas («… y 590 más»): el resto, con su filtro. Avisos:

- tablas que **no existen** en el destino (no se cargan);
- tablas con columnas **obligatorias en el destino** que el origen no tiene (su carga fallará);
- destino **con filas** sin vaciar (se añaden; pueden duplicarse claves);
- **ciclos** de FK;
- motor sin gestión de constraints (hasta la 4.0.0, SQLite);
- desde la 3.10.0, con vaciado, **tablas hijas que no se vuelcan** (`TRUNCATE_OUTSIDE_CHILDREN`): en MariaDB/MySQL sus
  filas quedan huérfanas; en los demás motores el vaciado puede fallar;
- con vaciado en MariaDB/MySQL, si el usuario **no ve todas las tablas** del destino (`TRUNCATE_CHILDREN_UNKNOWN`): puede
  haber hijas que no se nombran;
- desde la 3.3.0, **Tipos y datos**: los avisos del plan de util_bbdd que no cubren los anteriores (`TYPE_NARROWING`,
  `TYPE_LOB_TO_VARCHAR`, `TYPE_TZ_LOSS`, `TYPE_UNSUPPORTED_SOURCE`, `ORACLE_EMPTY_STRING`…), 10 como mucho.

Con la lectura consistente (3.14.0) hay un aviso propio, **Lectura consistente**: si se pierde el paralelo
(`CONSISTENT_READ_SERIALIZED`) y qué tablas quedan fuera (`CONSISTENT_READ_NON_TRANSACTIONAL`).

«Apartar» funciona igual en todos los motores (también con destino Oracle) y, con origen SQLite, las fechas guardadas
como texto ISO se cargan como fechas.

### Informe Excel de la vista previa

Desde la 3.17.0 (util_bbdd 10.0.0), **Vista previa (Excel)** descarga `vista_previa_volcado.xlsx`, con cuatro hojas:
resumen, orden de carga, avisos y columnas sin correspondencia. La hoja de avisos los lleva **todos**, también los que la
pantalla enseña aparte. No lleva datos de las filas. Si no se puede escribir, la vista previa vale igual y
la pantalla lo dice.

### Lectura consistente

Por defecto, cada tabla se lee cuando le toca. Si otra aplicación escribe en el origen durante el volcado, el destino
puede quedar con pedidos cuyo cliente no se copió. Con **Todas las tablas en el mismo momento** se copia el origen tal
como estaba al empezar la carga.

| Origen | Cómo se lee | Requisitos y límites |
|---|---|---|
| PostgreSQL | Varias conexiones con la misma foto; conserva el paralelo | Al menos 2 conexiones en `pool_size` + `max_overflow` |
| MySQL y MariaDB | Una conexión, tabla por tabla | Las tablas que no son InnoDB quedan fuera; la vista previa las nombra |
| SQL Server | Una conexión, tabla por tabla | El administrador activa antes `ALLOW_SNAPSHOT_ISOLATION` en la base |
| Oracle | Una conexión, tabla por tabla | No con el usuario `SYS`; en volcados largos, *undo* suficiente (`ORA-01555`); una tabla creada hace unos segundos da `ORA-01466`: repite el volcado |
| SQLite | Una conexión, tabla por tabla | Ni en memoria ni con el mismo fichero como destino |

- No usa la copia en el servidor: el resultado dice «No: lectura consistente».
- Si no se puede garantizar, la vista previa falla con el motivo y no se escribe nada. El volcado lo comprueba otra vez.
- Si se pierde la conexión a mitad, las tablas que faltan quedan en error: nunca se sigue con datos de otro momento.
- La foto es la del inicio de la **carga**, no la de la vista previa: las filas pueden no coincidir con las que mostró.
- En PostgreSQL, un `TRUNCATE` o un cambio de estructura en esas tablas espera a que termine el volcado.

## 2. Volcar

Requisitos (si falta alguno, el panel *Volcar los datos* explica cuál): permiso **«Escribir datos»** del rol
([roles y permisos](usuarios_y_sesiones.md#roles-y-permisos)), ser **propietario** del proyecto, conexión destino **no** de solo lectura y vista
previa de **menos de 60 minutos**.

**Volcar en «destino»…** abre la confirmación: marca que has revisado la vista previa y escribe el alias del destino.
Si la vista previa **vacía el destino**, el botón es *Vaciar y volcar*, se indica cuántas filas se borrarán y hay que
escribir también **VACIAR**.

El volcado usa exactamente los parámetros de la vista previa. Antes de escribir vuelve a analizar las tablas: si la
estructura cambió (tablas, columnas u orden) o algún alias apunta ya a otra conexión, falla con `preview_changed`
sin tocar nada. No se puede volcar mientras haya una migración o un volcado en curso sobre el mismo destino.

Mientras carga, el detalle muestra las tablas terminadas y las filas escritas de la tabla en curso.

> **Destino MariaDB o MySQL**: util_bbdd usa por defecto `read_timeout = 30` y `write_timeout = 60` (segundos de
> espera del cliente por sentencia). Durante el volcado, las consultas al catálogo pueden esperar a los bloqueos del
> vaciado y de los índices secundarios, y pasar de 30 s corta la conexión: falla con
> `util_bbdd falló (InterfaceError)` y `Lost connection to server during query` en `volcado.jsonl`. Sube los dos
> parámetros en la conexión destino (p. ej. `600`) antes de volcar. Desde la 3.2.0, en MariaDB `query_timeout` corta
> también las escrituras: en la conexión destino déjalo en 0 o con un valor holgado
> ([conexiones](conexiones.md#crear-una-conexión)).

> Un volcado **en curso se puede cancelar** (con confirmación): para **entre lotes**, deshace la tabla en curso,
> reactiva las constraints y termina como *cancelado*. Las tablas ya terminadas **quedan cargadas** en el destino; el
> resultado las lista y el detalle por tabla está en `volcado.jsonl`. Si se agota el tiempo máximo
> (6 h por defecto, ajustable en *Administración → Límites de las ejecuciones*), el proceso se termina a mitad: ver [Constraints sin
> restaurar](#constraints-sin-restaurar).

## 3. Resultado

El detalle del volcado muestra, por tabla, estado, filas en origen y en destino antes y después, filas apartadas y el
error (solo la primera línea del motor, sin los valores de las filas que lo provocaron). Desde la 3.10.0, también la
**diferencia** con las filas esperadas (las que había, más las del origen, menos las apartadas) y, si se pidió, qué pasó
con la copia en el servidor. Desde la 3.14.0, **Lectura consistente aplicada** confirma que el origen se leyó en un
mismo momento. Si la diferencia no es cero sale un aviso y el filtro **No cuadran**, pero la ejecución es
correcta: otra aplicación pudo escribir durante el volcado. Una tabla que no se pudo vaciar queda en error y no se
carga. Como en la vista previa
(2.6.0), la lista se pagina y se busca, los contadores (**Con incidencias**, **Con error**, **Con rechazos**) la
filtran, con más de 50 tablas empieza en **Con incidencias**, y se descarga en CSV. También las
**constraints que no se reactivaron** (p. ej. filas huérfanas). El **informe Excel** de util_bbdd (`volcado.xlsx`) se
descarga con **Informe del volcado (Excel)**, el botón principal de *Resultado del volcado* (2.4.0). En Artefactos:
`result.json` y el rastro de auditoría `volcado.jsonl` (JSON Lines, un registro por línea), ambos con vista previa
resaltada, y `rechazos.csv` (si se apartaron filas: contiene datos de negocio).

Desde la 3.19.0, si el volcado desactivó índices y alguno no se pudo reconstruir, el resultado muestra **Hay índices sin
reconstruir** con el error de cada uno. Los datos están cargados y el volcado no falla: vuelve a crear esos índices en el destino.

### Constraints sin restaurar

Con destino SQL Server, PostgreSQL u Oracle, util_bbdd anota qué desactiva antes de cargar. Si el proceso del volcado
muere (se agota el tiempo máximo, se reinicia el worker) o alguna constraint no se puede reactivar, el resultado
muestra **Constraints sin restaurar** con las tablas o constraints afectadas: el destino no comprueba sus claves
foráneas hasta restaurarlas. Mientras tanto no se puede volcar otra vez en ese destino ni purgar ese volcado (la
retención tampoco lo purga).

- Si el proceso murió, el worker lanza **solo** una restauración (`dump_restore`) con los mismos controles que el
  volcado.
- Si no, o si esa restauración falla, el propietario con «Escribir datos» pulsa **Restaurar constraints…** y
  escribe el alias del destino. Una constraint que no se puede reactivar (filas que no la cumplen) sigue pendiente:
  corrige los datos y vuelve a restaurar.

En MySQL/MariaDB las constraints se desactivan solo en la sesión del volcado y vuelven solas al cerrarse; en
SQLite, desde la 4.0.0 (util_bbdd 11.0.0), se apagan durante la carga y se encienden al terminar, y las filas huérfanas
salen en el resultado. Si una tabla que no se vuelca apunta a otra que se vacía, inclúyela en el volcado: si no,
la tabla queda en error, sin vaciarse.

## Errores frecuentes

| Código | Causa | Qué hacer |
|---|---|---|
| 403 al volcar | Sin «Escribir datos» o sin ser propietario | Pídelo a un administrador o al propietario |
| 422 «más de 60 minutos» | Vista previa antigua | Lanza otra vista previa |
| `preview_changed` | Cambiaron tablas o columnas desde la vista previa | Repite la vista previa y revísala |
| `dump_partial` | Alguna tabla falló o alguna constraint no se reactivó | Revisa el resultado por tabla; corrige los datos o el destino |
| 409 «constraints sin restaurar» | Un volcado anterior sobre ese destino las dejó desactivadas | Restáuralas desde el resultado de ese volcado |
| «La conexión apunta ahora a otra base de datos» | Se editó la conexión destino después del volcado | Haz que vuelva a apuntar a la base del volcado y restaura; no se ha cambiado nada |
| `restore_partial` | Alguna constraint no se pudo reactivar al restaurar | Corrige las filas que no la cumplen y vuelve a restaurar |
| `invalid_params` | Tabla o schema inexistente en el origen, o ninguna tabla casa con los patrones | Revisa los nombres en el explorador o usa **Probar patrones** |
