# Notas de W-11: `.csv.gz` y Parquet en la carga bulk

## Decisiones aplicadas (D-1 a D-5, todas a)

- **D-1**: Parquet con `pyarrow>=26.0.1`. En la imagen ocupa 170 MB, y la imagen pasa de 817 MB a 1,05 GB. El plan
  estimaba unos 90 MB, medido en Windows; en Linux es casi el doble.
- **D-2**: se guarda el fichero tal como llega (`<id>.csv.gz`, `<id>.parquet`) y cada lectura lo descomprime por
  bloques.
- **D-3**: no cambian los valores por defecto; textos en el selector, en *Administración → Almacenamiento* y en
  `troubleshooting.md`.
- **D-4**: en Parquet, `bulk_max_rows` se comprueba en la subida (`check_content(..., max_rows=)`, desde el pie).
- **D-5**: en `develop`, sin versión propia (`[Unreleased]`).

## Hallazgo de IMPLEMENT: el pie de Parquet no acota la memoria

El plan proponía acotar Parquet con la suma de `total_byte_size` de los grupos de filas. La prueba de la bomba no
falló: 2000 filas con el mismo texto de 1000 caracteres ocupan menos de 64 KB en disco y unos KB sin comprimir, porque
Parquet guarda el texto una vez en un diccionario. Leídas son 2 MB, y con más filas pueden ser GB.

**Solución**: el pie sigue como filtro rápido. Si cabe, `_parquet_decoded_bytes` recorre el fichero con los textos y
binarios como diccionario (`read_dictionary`, sin expandirlos) y suma lo que ocuparían leídos: `take` de las
longitudes del diccionario por los índices de cada fila. Para en cuanto pasa del tope. Con 1M de filas, la subida tarda
de 0,5 a 0,8 s.

## AUDIT_CODE

- **Seguridad**:
  - bomba gzip: `GzipFile.read(n)` nunca devuelve más de `n` bytes y el recuento corta al pasar el tope, sin escribir
    nada descomprimido;
  - bomba de diccionario en Parquet: cubierta (arriba);
  - pie de Parquet: límites de Thrift de pyarrow por defecto, y el pie está acotado por `upload_max_mb`;
  - columnas anidadas: rechazadas;
  - errores: solo el tipo de excepción (`_reading`), nunca contenido del fichero;
  - riesgo residual, **sin verificar**: un Parquet manipulado cuyas páginas declaren un tamaño descomprimido falso.
    La pasada de la subida lee el fichero entero, de bloque en bloque, así que la memoria la acota cada página, no el
    fichero. No se ha probado con un fichero manipulado a mano; queda como candidato para `/security-review`.
- **Compatibilidad**: `Upload.kind` crece con `csv.gz` y `parquet` (el esquema lo declara como texto). El CSV normal
  sigue igual: la detección del separador vuelve a leer en modo texto, como antes. `openapi` solo cambia descripciones.
- **Rendimiento** (1M de filas, en caliente): una pasada de lectura cuesta 1,1 s en `.csv`, 1,6 s en `.csv.gz` y
  0,2-0,3 s en Parquet.
- Veredicto: **GO**.

## Verificación

| Comprobación | Resultado | Log |
|---|---|---|
| Unitarias nuevas (`tests/unit/test_upload_formats.py`) | 18 passed (Windows y Linux) | — |
| API (`tests/api/test_bulk.py`: tipos, bomba gzip, vista previa y carga desde `.csv.gz` y Parquet) | passed | — |
| Frontend (`bulk.test.tsx`: selector y Parquet sin opciones de CSV) | 17 passed | — |
| Puerta: 1M de filas en el banco (`scripts/carga_1m.py`) | las 6 combinaciones cargan 1 000 000 de filas | `build/logs/w11_carga_1m.txt` |

Puerta de salida (vista previa y carga, en segundos; en cada motor el `.csv.gz` va primero, en frío):

| Motor | Formato | Tamaño | Subida | Vista previa | Carga |
|---|---|---|---|---|---|
| PostgreSQL | `.csv.gz` | 25,0 MB | 0,45 | 12,05 | 13,08 |
| PostgreSQL | `.csv` | 76,6 MB | 0,00 | 6,34 | 8,60 |
| PostgreSQL | Parquet | 37,5 MB | 0,64 | 5,20 | 7,25 |
| MariaDB | `.csv.gz` | 25,0 MB | 0,44 | 14,22 | 24,19 |
| MariaDB | `.csv` | 76,6 MB | 0,00 | 13,00 | 20,20 |
| MariaDB | Parquet | 37,5 MB | 0,54 | 13,40 | 20,99 |

En caliente, la diferencia del `.csv.gz` es de unos 0,5 s por pasada (la vista previa hace 2 o 3). El resto, en
PostgreSQL, es el arranque en frío.
