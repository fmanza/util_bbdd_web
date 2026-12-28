# Explorador y SQL

El **explorador** (botón **Explorar** en la ficha de una conexión) recorre la base de datos sin lanzar ejecuciones.

<a id="navegar"></a>

## Navegar

- Elige el **schema** y la lista enseña sus tablas, vistas y rutinas. Los schemas del sistema están ocultos salvo que
  marques **Mostrar schemas del sistema**.
- **Filtrar objetos** busca en los tres grupos a la vez. Sin búsqueda, un grupo con más de 40 nombres tiene botones de
  **letra inicial** (las tildes no cuentan; los números van en *0-9* y lo demás en *Otros*). Debajo están las páginas.
- Los metadatos del schema se leen una vez y se guardan; debajo de la lista se ve cuándo («Leído: …»). **Refrescar**
  los vuelve a leer de la base de datos (por ejemplo, tras crear tablas); editar la conexión también los descarta.
- Al elegir una tabla, sus pestañas enseñan las **Columnas**, las **Claves** (primaria, únicas y checks), los
  **Índices**, las **Relaciones** (claves foráneas en los dos sentidos: *Referencia a* y *Referenciada por*) y su
  **DDL** con resaltado y **Copiar DDL**. De una vista o rutina se ve su DDL. Encima del DDL de una tabla se indica si
  lo da el motor o está reconstruido desde el catálogo.

<a id="queries"></a>

## Queries nombradas

Consultas preparadas por un administrador para cada motor. Se ejecutan con sus parámetros (solo identificadores o
números) y devuelven como mucho el número de filas configurado.

<a id="resultado"></a>

## Leer el resultado de una consulta

**Buscar en el resultado** mira en todas las columnas, la cabecera de cada una ordena, y las filas van de 25 en 25.
**CSV de todo** descarga las filas recibidas. Si el resultado está recortado al máximo de filas, el CSV también. Los
textos de más de 2 000 caracteres llegan cortados y terminan en «…», también en el CSV.

<a id="sql"></a>

## SQL libre

Con el permiso *Ejecutar SQL libre*, siendo editor del proyecto y sobre una conexión **Solo lectura**, la pestaña
*SQL* del proyecto ejecuta consultas de lectura. Tienen un tiempo máximo y un máximo de filas.

No se admiten las que leen ficheros del servidor, avanzan una secuencia o consultan otro servidor
(servidores vinculados de SQL Server y enlaces `tabla@enlace` de Oracle).
