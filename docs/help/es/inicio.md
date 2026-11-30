# Primeros pasos

util_bbdd_web pone en el navegador las operaciones de **util_bbdd** sobre bases de datos MariaDB, MySQL, Oracle,
PostgreSQL, SQLite, SQL Server y HSQLDB: documentarlas, dibujar sus relaciones, compararlas, migrar su estructura a
otro motor, copiar sus datos y cargar ficheros.

<a id="conceptos"></a>

## Cómo se organiza

| Concepto | Qué es |
|---|---|
| **Conexión** | Los datos para conectar con una base de datos concreta. La contraseña se guarda cifrada y nadie la ve. |
| **Proyecto** | Tu espacio de trabajo: tiene miembros, conexiones asociadas con un **alias** (`origen`, `destino`…) y el historial de ejecuciones. |
| **Ejecución** | Una operación lanzada en un proyecto. Corre en segundo plano, enseña su progreso y guarda sus resultados. |
| **Artefacto** | Cada fichero que deja una ejecución: informes, scripts SQL, imágenes, registros… |

Todo lo que tarda (documentar, comparar, migrar, volcar, cargar) es una **ejecución**: puedes cerrar el navegador y
volver más tarde; el resultado queda en el historial del proyecto.

<a id="pasos"></a>

## Los cinco pasos

1. **Crea una conexión** en *Conexiones → Nueva conexión*: elige el motor, rellena sus datos y pulsa **Probar
   conexión**. Si el servidor no está permitido, pide a un administrador que lo añada a *Destinos permitidos*
   ([Conexiones](conexiones.md)).
2. **Explora** la conexión (botón **Explorar** en su ficha) para ver schemas, tablas, columnas y DDL
   ([Explorador](explorador.md)).
3. **Crea un proyecto** en *Proyectos → Nuevo proyecto* y, en su pestaña *Conexiones*, asocia la conexión con un
   alias ([Proyectos](proyectos.md)).
4. **Lanza una ejecución** desde la pestaña *Ejecuciones* del proyecto → **Lanzar ejecución**: eliges la operación a
   la izquierda y rellenas el formulario ([Ejecuciones](ejecuciones.md)).
5. **Revisa el resultado** en el detalle de la ejecución: cada operación tiene su visor, y los ficheros se descargan
   uno a uno o en un ZIP.

La tarjeta **Primeros pasos** de la página de inicio marca lo que ya has hecho.

<a id="operaciones"></a>

## Qué operación necesito

| Quieres… | Operación |
|---|---|
| Ver tablas, columnas, índices y su DDL; consultar | [Explorador](explorador.md) (no es una ejecución) |
| Un documento con todo el diccionario de datos | [Documentación de la base de datos](documentacion.md) |
| Ver cómo se relacionan las tablas | [Grafo de relaciones](grafo.md) |
| Saber qué cambió entre dos esquemas | [Comparación de esquemas](comparacion.md) |
| Crear la estructura en otro motor | [Plan de migración DDL](migracion.md) |
| Copiar filas de una base de datos a otra | [Volcado de datos](volcado.md) |
| Insertar, actualizar o borrar filas desde un CSV o un Excel | [Carga bulk](carga.md) |

El **centro de ayuda** tiene además un asistente que te hace estas preguntas.

<a id="escritura"></a>

## Escribir en una base de datos

Aplicar una migración, volcar o cargar datos se hace **siempre en dos pasos**: primero una **vista previa** (o modo
seco) que no escribe nada y enseña qué pasará; después, desde ella, la **escritura**, que solo puede lanzar el
propietario del proyecto con el permiso correspondiente, escribiendo el alias del destino para confirmar. Ninguna
operación escribe en una conexión marcada como **Solo lectura**.

<a id="ayuda"></a>

## Cómo usar la ayuda

- El botón **?** de la cabecera (o la tecla **F1**) abre la ayuda de la pantalla en la que estás.
- En los resultados, **Cómo leer esta sección** explica cada parte; en «Lanzar ejecución», el icono **?** de cada
  tarjeta explica sus opciones.
- El **centro de ayuda** (*Ayuda* en el menú de tu nombre) reúne todas las páginas, un buscador, el
  [glosario](glosario.md) y las [preguntas frecuentes](preguntas.md).
