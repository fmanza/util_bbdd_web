# Explorador y SQL

El **explorador** (botón **Explorar** en la ficha de una conexión) recorre la base de datos sin lanzar ejecuciones.

<a id="navegar"></a>

## Navegar

- Elige el **schema** y la lista enseña sus tablas, vistas y rutinas, con búsqueda.
- Al elegir un objeto ves sus **columnas**, **índices**, **claves foráneas** y su **DDL** con resaltado y **Copiar**.

<a id="queries"></a>

## Queries nombradas

Consultas preparadas por un administrador para cada motor. Se ejecutan con sus parámetros (solo identificadores o
números) y devuelven como mucho el número de filas configurado.

<a id="sql"></a>

## SQL libre

Con el permiso *Ejecutar SQL libre*, siendo editor del proyecto y sobre una conexión **Solo lectura**, la pestaña
*SQL* del proyecto ejecuta consultas de lectura. Tienen un tiempo máximo y un máximo de filas.
