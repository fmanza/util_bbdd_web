# Conexiones y motores

Una **conexión** guarda los datos para conectar con una base de datos. La contraseña se cifra al guardarla y no se
vuelve a mostrar a nadie, tampoco a los administradores.

<a id="crear"></a>

## Crear una conexión

1. *Conexiones → Nueva conexión*.
2. Elige el **motor**: el formulario cambia y pide sus parámetros en bloques (*Destino*, *Credenciales*, *Cifrado*,
   *Tiempos de espera*…). Cada campo explica debajo qué espera y en qué unidad; lo menos habitual está plegado en
   *Opciones avanzadas* dentro de cada bloque.
   En **Oracle**, elige en *Destino* cómo localizar la base de datos: nombre de servicio, SID o DSN. Solo se guarda
   el que elijas.
3. Escribe la **contraseña** si el motor la usa.
4. Marca **Solo lectura** si nunca debe escribirse en ella (recomendado para producción).
5. Si tienes el permiso *Compartir conexiones*, elige la **Visibilidad**: *Privada* (solo tú) o *Compartida* (ver
   [Conexiones compartidas](#compartidas)).
6. **Crear conexión**.

Todo parámetro que sea una **ruta** se escribe relativo a la carpeta de ficheros del servidor (`UBW_FILES_DIR`) y el
fichero tiene que estar dentro de ella: el fichero de SQLite, el JAR de HSQLDB, los certificados TLS (`tls_ca`,
`tls_cert`, `tls_key`), la ruta del cliente de Oracle o el socket Unix de MariaDB/MySQL. Pide al administrador que
deje allí el fichero. En Oracle, `tls_ca` (la CA con la que validar el certificado del servidor) solo vale en modo
*thin*; en modo *thick* la CA va en el wallet.

Para **editar** una conexión, en su detalle pulsa **Editar**. Deja la contraseña vacía para conservar la guardada. Una
conexión compartida la puede modificar quien tenga el permiso *Compartir conexiones* en su rol.

<a id="duplicar"></a>

## Duplicar una conexión

En el detalle de una conexión (también de una compartida), **Duplicar** abre el alta rellena con su motor,
descripción y parámetros, y un nombre como «Ventas (copia)». Cambia lo que necesites (p. ej. el servidor o la base
de datos) y pulsa **Crear conexión**. La **contraseña no se copia nunca**: escríbela. La copia es tuya, privada y de
solo lectura; la original no cambia.

<a id="probar"></a>

## Probar y comprobar

- **Probar conexión** abre una conexión de prueba y dice si funciona y con qué versión del motor.
- **Readiness** revisa la configuración del servidor, la conexión, los privilegios y el espacio, y recomienda qué
  cambiar. Los resultados salen agrupados por tema; con **Para qué la usas** (*Leer*, *Escribir*, *Cargar*) ves solo
  lo que importa para lo que vas a hacer.

Si falla con «destino no permitido», el servidor no está en *Destinos permitidos*: un administrador debe añadirlo.

<a id="solo-lectura"></a>

## Solo lectura

Una conexión **Solo lectura** se puede explorar, documentar, comparar y usar como **origen**, pero nunca como destino
de una migración, un volcado o una carga. El SQL libre del explorador solo se permite en conexiones de solo lectura.

<a id="compartidas"></a>

## Conexiones compartidas

Quien tenga el permiso *Compartir conexiones* puede crear conexiones **compartidas**: otros usuarios las asocian a sus
proyectos y las usan sin ver la contraseña. Las personales solo las ves tú.

<a id="motores"></a>

## Motores

*Motores* enseña cada motor con sus versiones, drivers (y si están instalados en el servidor), capacidades y los
parámetros de conexión que admite, con su tipo, su valor por defecto y su explicación.

<a id="preparar"></a>

## Preparar la base de datos

En la ficha de un motor, **Preparar la base de datos** explica qué revisa el readiness y por qué, y qué privilegios
necesita el usuario. Pásaselo al administrador de la base de datos antes de crear la conexión.
