# Conexiones y motores

Una **conexión** guarda los datos para conectar con una base de datos. La contraseña se cifra al guardarla y no se
vuelve a mostrar a nadie, tampoco a los administradores.

<a id="crear"></a>

## Crear una conexión

1. *Conexiones → Nueva conexión*.
2. Elige el **motor**: el formulario cambia y pide sus parámetros (servidor, puerto, base de datos o servicio,
   usuario…). Cada campo explica debajo qué espera.
3. Escribe la **contraseña** si el motor la usa.
4. Marca **Solo lectura** si nunca debe escribirse en ella (recomendado para producción).
5. **Crear conexión**.

Para SQLite y otros motores de fichero, el fichero tiene que estar en la carpeta de ficheros del servidor: pídeselo
al administrador.

<a id="duplicar"></a>

## Duplicar una conexión

En el detalle de una conexión (también de una compartida), **Duplicar** abre el alta rellena con su motor,
descripción y parámetros, y un nombre como «Ventas (copia)». Cambia lo que necesites (p. ej. el servidor o la base
de datos) y pulsa **Crear conexión**. La **contraseña no se copia nunca**: escríbela. La copia es tuya, privada y de
solo lectura; la original no cambia.

<a id="probar"></a>

## Probar y comprobar

- **Probar conexión** abre una conexión de prueba y dice si funciona y con qué versión del motor.
- **Readiness** comprueba qué necesita el motor en el servidor (drivers, librerías) y recomienda qué falta.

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
parámetros de conexión que admite, con su tipo y su valor por defecto.
