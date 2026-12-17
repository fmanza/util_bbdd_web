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

Tiempo máximo general, parada por inactividad del grafo y límite de cada operación, en minutos. Se aplican sin
reiniciar; las variables `UBW_JOB_*` del servidor son el valor por defecto.

<a id="almacenamiento"></a>

## Almacenamiento

Cuota por usuario, retención de ejecuciones (por días y por proyecto), purga al llegar a la cuota y límites de los
ficheros de carga. Guardar enseña antes qué se purgaría; **Aplicar ahora** pide la pasada al servidor.
