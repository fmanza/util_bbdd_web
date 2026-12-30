# Administración

Cada sección aparece solo si tu rol tiene su permiso.

<a id="usuarios"></a>

## Usuarios

Altas, edición, rol, cuota propia, desactivar, desbloquear, restablecer la contraseña, borrar (si no tiene
dependencias) y transferir sus proyectos y conexiones a otro usuario. Los permisos de un usuario son los de su rol;
cambiar el rol cierra sus sesiones. Siempre queda al menos un administrador activo.

<a id="roles"></a>

## Roles

Un rol es un nombre y una lista de permisos, agrupados como el menú. *Administrador* tiene todos y *Usuario* ninguno;
no se cambian ni se borran. Solo puedes dar permisos que tienes.

<a id="sesiones"></a>

## Sesiones

Sesiones abiertas con su usuario, IP y última actividad; se pueden cerrar.

Después, los **tokens de API** de todos los usuarios, con sus permisos, su último uso y cuándo caducan; se pueden revocar.
Para que alguien pueda crearlos, dale un rol con el permiso *Usar tokens de API*. Desactivarlo, cambiarle el rol o quitar
el permiso al rol también los revoca, y no se recuperan al devolverlo. Restablecerle
la contraseña **no** los revoca: si su cuenta está comprometida, revócalos aquí.

Debajo, la **política de sesión y contraseñas**: cierre por inactividad, duración máxima de una sesión, intentos antes
de bloquear la cuenta, duración del bloqueo y longitud mínima de contraseña (nunca menos de 12). La inactividad vale
para todas las sesiones; la duración máxima, para las que se inicien después; la longitud, para las contraseñas nuevas
o cambiadas.

Y los **límites de peticiones**: peticiones por minuto con sesión y sin sesión, intentos de inicio de sesión por minuto,
inicios de sesión fallidos en 15 minutos y subidas de ficheros por hora. Se aplican sin reiniciar, también a las
sesiones abiertas. Cada uno tiene un mínimo para no bloquear la propia aplicación y, los del inicio de sesión, un
máximo para seguir frenando la fuerza bruta. Si el rate limiting está desactivado en el servidor, la tarjeta lo avisa.

<a id="destinos"></a>

## Destinos permitidos

Servidores y redes a los que se puede conectar (nombre, IP, red o comodín). Sin entrada, las conexiones a ese servidor
fallan con «destino no permitido».

<a id="auditoria"></a>

## Auditoría

Inicios de sesión, cambios de configuración y escrituras en bases de datos, con quién, cuándo, desde dónde y el
detalle. Se filtra por tipo y se busca.

<a id="plantillas"></a>

## Plantillas

Plantillas Word y Excel y mapas de trazabilidad globales, disponibles en todos los proyectos.

<a id="queries"></a>

## Queries nombradas

Consultas reutilizables del explorador, por motor, con parámetros.

<a id="ejecuciones"></a>

## Todas las ejecuciones

Las ejecuciones de todos los proyectos. Eliminar una (o todas las de un proyecto) borra filas y ficheros y no se
deshace; queda en la auditoría.

<a id="limites"></a>

## Límites de las ejecuciones

Tiempo máximo general, parada por inactividad del grafo y límite de cada operación, en minutos; **capacidad**
(ejecuciones simultáneas, ejecuciones por usuario, procesos de dibujo por grafo y memoria máxima por ejecución) y
límites del **explorador y las conexiones** (tiempo y filas de una consulta, lectura de metadatos y prueba de conexión).
Se aplican sin reiniciar; las variables `UBW_*` del servidor son el valor por defecto.

Una ejecución que pasa de la memoria máxima se detiene («Superó la memoria máxima por ejecución») y conserva los
ficheros que ya generó. La memoria se mide cada segundo, así que el tope de memoria del servidor sigue siendo el
definitivo.

<a id="almacenamiento"></a>

## Almacenamiento

Cuota por usuario, retención de ejecuciones (por días y por proyecto), purga al llegar a la cuota, límites de los
ficheros de carga y de las plantillas de documento (tamaño y número por catálogo). Guardar enseña antes qué se purgaría; **Aplicar ahora** pide la pasada al servidor.

<a id="imagen"></a>

## Imagen del servidor

Qué motores opcionales admite la imagen instalada: **Oracle en modo thick** (Oracle 11g), **SQL Server por ODBC** y
**HSQLDB**. Cada variante enumera sus piezas y dice cuál falta. No conecta con ninguna base de datos. Para añadir una
variante hay que construir la imagen con el argumento que se indica y recrear los contenedores.
