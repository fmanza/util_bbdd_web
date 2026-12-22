# Mi cuenta

En el menú con tu nombre (arriba a la derecha).

<a id="contrasena"></a>

## Contraseña

**Cambiar contraseña**: al menos 12 caracteres, que no sea una contraseña común ni tu nombre de usuario. Tras 5
intentos fallidos seguidos la cuenta se bloquea 15 minutos.

<a id="preferencias"></a>

## Idioma y tema

El **idioma** de la interfaz (español o inglés) y el **tema** (claro, oscuro o el del sistema) se guardan en tu cuenta
y te siguen en cualquier navegador.

<a id="notificaciones"></a>

## Notificaciones

La **campana** de la cabecera avisa cuando termina una ejecución que lanzaste, aunque no tengas abierto su detalle; el
número es cuántas quedan sin leer. Al abrirla ves las últimas con su operación, proyecto, estado y duración; pulsar
una abre la ejecución y la marca como leída, y **Marcar todas como leídas** las limpia.

En **Avisarme de mis ejecuciones** eliges cuáles: *las de más de 1 minuto y los fallos* (por defecto), *todas* o
*ninguna*. Solo recibes las tuyas, y si ya no eres miembro del proyecto la ejecución no se abre. Se borran a los 90
días. Mirar la campana no cuenta como actividad: la sesión se cierra por inactividad igual que sin ella.

<a id="tokens"></a>

## Tokens de API

Para que un programa, como tu CI, consulte y lance ejecuciones en tu nombre. Aparece si tu rol tiene el permiso *Usar
tokens de API*.

1. En **Nuevo token**, ponle un nombre, elige sus permisos y en cuántos días caduca (365 como máximo), y escribe tu
   contraseña.
2. Cópialo al crearlo y guárdalo como un secreto: no se vuelve a mostrar.
3. Envíalo en la cabecera `Authorization`, sin cookies:

```bash
curl -H "Authorization: Bearer $UBW_TOKEN" https://servidor/api/v1/runs
curl -X POST -H "Authorization: Bearer $UBW_TOKEN" https://servidor/api/v1/projects/5/presets/3/runs
```

- *Ver ejecuciones*: tus proyectos, sus ejecuciones, los resultados y las descargas.
- *Lanzar ejecuciones*: ejecuciones guardadas y operaciones que no escriben en una base de datos destino, en los
  proyectos donde seas editor.

Un token no llega a conexiones, SQL, administración ni otros tokens. Puedes tener 10 vigentes. **Revocar** lo anula al
momento; también se revocan si te desactivan la cuenta o te cambian el rol. Cambiar la contraseña **no** los revoca: si
crees que alguien ha entrado en tu cuenta, revócalos también.

<a id="espacio"></a>

## Mi espacio

Cuánto ocupan tus ejecuciones y ficheros subidos frente a tu cuota. Purgar ejecuciones antiguas libera espacio.
