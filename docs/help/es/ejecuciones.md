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
- **Guardar ejecución** la guarda con un nombre para lanzarla otra vez desde el proyecto (ver abajo).
- **Cancelar** la para; las escrituras solo paran entre pasos y se confirma antes.
- **Descargar ZIP** baja todos los ficheros.
- **Purgar** borra los ficheros para liberar espacio; el resumen queda en el historial.

<a id="guardadas"></a>

## Ejecuciones guardadas

Para repetir una ejecución sin rellenar el formulario, ábrela y pulsa **Guardar ejecución**: se guardan la operación y
sus parámetros con el nombre que le des (único en el proyecto). La pestaña **Ejecuciones guardadas** del proyecto las
lista; **Lanzar** crea una ejecución nueva con esos parámetros y abre su detalle. Lanzar, renombrar y borrar es para
editores y propietarios; los lectores solo las ven.

- Solo se guardan operaciones con formulario: aplicar una migración, volcar o cargar datos y restaurar exigen cada
  vez su vista previa y su confirmación.
- Si una ejecución guardada deja de valer (por ejemplo, se quitó del proyecto una conexión que usa), aparece **No
  válida** con el motivo y no se puede lanzar. Vuelve a guardarla desde una ejecución correcta.
- Borrarla no borra las ejecuciones que lanzó.

<a id="artefactos"></a>

### Programarlas

Con **Programar**, un editor hace que una ejecución guardada se lance sola cada día, cada semana o cada mes, a la hora
y en la zona horaria que elija. La tabla muestra la próxima y la última.

- Se lanza **en nombre de quien guardó la programación**, con los permisos, la cuota y los límites que tenga en ese
  momento. Si otro editor la cambia, pasa a lanzarse en el suyo.
- Si tienes la cola llena, espera a que haya sitio. Si pasa más de una hora (también con el servicio parado), o si la
  ejecución anterior sigue en marcha, ese lanzamiento se omite y se espera al siguiente. La tabla dice por qué.
- Tras **tres lanzamientos fallidos seguidos** (por ejemplo, porque se quitó una conexión del proyecto) se desactiva y
  avisa en la campana, salvo que tengas los avisos en *Ninguna*. Corrige la causa y vuelve a activarla.
- En un mes sin el día elegido se lanza el último día. Si el cambio de hora se salta la hora elegida, se lanza una hora
  más tarde; si la repite, solo la primera vez.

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
