# Proyectos

Un **proyecto** reúne a las personas, las conexiones y las ejecuciones de un trabajo.

<a id="crear"></a>

## Crear un proyecto

*Proyectos → Nuevo proyecto*: nombre y descripción. Quien lo crea es su **propietario**.

<a id="miembros"></a>

## Miembros y roles

| Puede… | Lector | Editor | Propietario |
|---|:-:|:-:|:-:|
| Ver el proyecto, su historial y descargar resultados | ✓ | ✓ | ✓ |
| Lanzar, cancelar, relanzar y purgar ejecuciones | | ✓ | ✓ |
| Asociar conexiones y subir plantillas | | ✓ | ✓ |
| Gestionar miembros y ajustes, borrar el proyecto | | | ✓ |
| Escribir en una base de datos destino | | | ✓ y el permiso *Escribir datos* (volcado, carga) o *Aplicar DDL* (migración) de su rol |

En *Miembros*, escribe al menos dos letras del usuario para ver sugerencias.

<a id="conexiones"></a>

## Conexiones del proyecto

En la pestaña *Conexiones* asocias conexiones con un **alias** (`origen`, `destino`, `produccion`…). Los
formularios de las operaciones usan el alias, así el mismo proyecto sirve aunque cambie la conexión que hay detrás.

<a id="plantillas"></a>

## Plantillas

Plantillas Word y Excel y mapas de trazabilidad para la documentación. Las del proyecto solo las usan sus miembros;
las globales las sube un administrador.

<a id="ajustes"></a>

## Ajustes

Cambiar nombre y descripción o borrar el proyecto (solo el propietario). Borrarlo elimina también sus ejecuciones.
