# Ejecuciones

Una **ejecución** es una operación lanzada en un proyecto. Corre en segundo plano en el servidor.

<a id="lanzar"></a>

## Lanzar

En el proyecto, *Ejecuciones → Lanzar ejecución*. A la izquierda eliges la operación (agrupadas por intención); a la
derecha, el formulario en tarjetas. Las opciones menos usadas están en **Opciones avanzadas**. El pie del formulario
resume qué hará (por ejemplo, «Solo lee la conexión») y avisa si algo es delicado. Debajo del título se ve su
**tiempo máximo**.

La categoría *Diagnóstico* tiene la operación *Prueba del motor de ejecuciones*: una ejecución simulada que comprueba
que el servidor procesa ejecuciones. Hace unos *Pasos* con una espera (*Segundos por paso*), puede *Fallar a
propósito* para ver cómo se muestra un error y, si eliges una *Conexión a probar*, la prueba desde el servidor. Genera
artefactos de ejemplo (Markdown, HTML, SQL y SVG) y no escribe en ninguna base de datos.

<a id="estados"></a>

## Estados

| Estado | Significa |
|---|---|
| En cola | Esperando un hueco del servidor |
| En curso | Trabajando: la barra y el mensaje enseñan el progreso |
| Correcta | Terminó bien |
| Fallida | Terminó con error: el mensaje explica por qué |
| Cancelada | Alguien la canceló |
| Purgada | Sus ficheros se borraron (a mano, por retención o por cuota); el resumen sigue en el historial |

<a id="detalle"></a>

## El detalle de una ejecución

De arriba abajo: cabecera con las acciones, estado y progreso, quién la lanzó y cuándo, **Configuración** (plegada:
los parámetros con que se lanzó; «Solo distintos del valor por defecto actual» deja ver lo que no es por defecto),
los **resultados** de la operación en secciones plegables y los **artefactos**.

- **Relanzar** crea una ejecución nueva con los mismos parámetros.
- **Cancelar** la para; las escrituras solo paran entre pasos y se confirma antes.
- **Descargar ZIP** baja todos los ficheros.
- **Purgar** borra los ficheros para liberar espacio; el resumen queda en el historial.

<a id="artefactos"></a>

## Artefactos

La lista enseña los ficheros con su tipo y tamaño, y la vista previa del elegido: SQL y JSON con resaltado y
**Copiar**, Markdown con formato, imágenes y HTML en un marco aislado. Lo que ya se ve en una sección de resultados
(informes Word y Excel, imágenes de grafos, el script del plan, el informe del volcado) no se repite: se dice cuántos
hay y dónde. `run.json` resume la ejecución y `run.log` es su registro.

<a id="limites"></a>

## Tiempo máximo

Cada operación tiene un tiempo máximo (documentación, grafos, comparación, volcado y carga bulk, 6 h; el resto, 1 h, salvo que un
administrador lo cambie). Si se supera, la ejecución se detiene, **conserva los ficheros generados** y el mensaje dice
el último progreso. Reduce el alcance (una tabla, un filtro) o pide al administrador que amplíe el límite.
