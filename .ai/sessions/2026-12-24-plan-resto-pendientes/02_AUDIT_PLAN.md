# AUDIT_PLAN: cinco pendientes de util_bbdd_web y util_bbdd

- fecha: 2026-12-24
- revisa: `01_PLAN.md`
- estado: aprobado el 2026-12-24 con las recomendaciones D1 a D6

## Revisión por punto

### 1. Prueba inestable — `GO`

- **Qué puede romper**: `safe_path` protege de salir del workspace. Quitar el prefijo no debe abrir nada: se hace
  después de resolver, y la comprobación `is_relative_to` se mantiene. Las pruebas de rutas peligrosas no se tocan.
- **Qué falta**: el CI es Linux, así que la prueba de la carrera solo correrá en Windows. Por eso el plan separa la
  función que quita el prefijo, que sí se prueba en el CI.
- **Alternativas descartadas**: reintentar la prueba oculta un fallo real. Crear las carpetas al encolar cambia más
  código. Repetir `resolve()` reduce la carrera, pero no la elimina.
- **Otros usos de `resolve()`** (`backend/app/domain/connections/params.py:67-72`, `backend/app/main.py:93-99`): no se
  amplía el cambio. No hay un caso conocido en que otro proceso cree esas carpetas a la vez.
- **Sobra**: el registro adicional que pedía el encargo. La causa ya está encontrada.

### 2. «Primeras filas» — `GO`

- **Qué puede romper**: con `tabIndex={0}` hay una parada más de tabulador en escritorio, aunque no haya nada que
  desplazar. Es un coste pequeño, y evita depender de cada navegador.
- **Qué falta**: medirlo en la aplicación real. La medida es de una página de prueba con los mismos componentes. La
  prueba de Playwright lo cubre.
- **Incoherencia**: las demás tablas con `Table.ScrollContainer` no llevan `tabIndex`. Si gusta, se unifica después;
  no en este cambio.
- **Las otras tablas sin contenedor**: arreglarlas sin medir sería inventar. Primero medir (decisión D2).

### 3. `_create_flat_sheet` — `GO`

- **Qué puede romper**: solo a quien use métodos privados. La prueba que llama a `_process_table` por posición falla si
  no se actualiza en el mismo cambio.
- **Cuidado**: borrar solo la función dejaría `data_flat` creciendo sin lector. Mejor las dos cosas juntas.
- **Valor**: bajo; es limpieza. No justifica una versión por sí solo: va con el punto 5.
- **No comprobado**: cuánta memoria se ahorra. No se promete mejora.

### 4. Etiquetas — `NO_GO` para publicarlas; `GO_CONDICIONAL` para alinear `v0.18.1` en local

- **No merece la pena publicarlas**: los commits ya están en `develop` y el CHANGELOG los cita. Publicar añade un
  riesgo visible (la «Latest» equivocada) y una `v2.0.0` que dice ser 1.2.0.
- **Dependencia externa**: que más de tres etiquetas a la vez no generen eventos está en la documentación de GitHub. No
  se ha probado aquí.
- **Condición para `v0.18.1`**: tu autorización, porque cambia una etiqueta de tu repositorio local.

### 5. Ejemplo de Oracle — `GO_CONDICIONAL`

- **Condición**: probarlo antes de documentarlo. Hoy solo está comprobado que la URL activa el modo thick, no que la
  migración termine en Oracle 11.
- **Qué puede fallar**: el banco usa la imagen reducida, y `DBMS_METADATA` da `ORA-39212` en ella (`.ai/HANDOFF.md:48`).
  No he comprobado si este ejemplo lo necesita: `PENDIENTE DE VERIFICAR`. Si lo necesita, haría falta la imagen
  completa, que no está descargada.
- **Efecto en el equipo**: hay que arrancar un contenedor del banco, que se deja como estaba. No toca la instancia de
  la web.

## Choques con las otras sesiones

| Sesión | Choque |
|---|---|
| Publicación de la 3.18.0 | La 3.18.1 debe salir después. Comparten `CHANGELOG.md` y los ficheros de versión |
| Dependencias de la web | Ningún fichero común en los puntos 1 y 2, salvo los de versión si también publica. Si sube Mantine, hay que repetir la prueba móvil del punto 2 |

Los puntos 3, 4 y 5 no tocan la web.

## Orden recomendado

1. Esperar a que la 3.18.0 esté publicada.
2. Web 3.18.1: punto 1 y punto 2, en commits separados.
3. Punto 5: probar en Oracle 11 y, si pasa, documentarlo.
4. Punto 3, y librería 10.0.2 con los puntos 3 y 5.
5. Punto 4: alinear `v0.18.1` en local. Es independiente; puede hacerse en cualquier momento.

La web no necesita la 10.0.2: los puntos 3 y 5 no cambian su comportamiento.

## Decisiones pendientes

| # | Decisión | Recomendación |
|---|---|---|
| D1 | ¿Arreglar `safe_path` en la 3.18.1? | Sí: es un fallo real en Windows y el arreglo es pequeño |
| D2 | ¿Solo «Primeras filas», o también las otras tablas sin contenedor? | Solo esta ahora. Medir las otras en el mismo e2e y traerte la lista |
| D3 | ¿Quitar también `data_flat` (menos memoria, sin medir)? | Sí. Si quieres la cifra antes, se mide primero |
| D4 | ¿Qué hacer con las cuatro etiquetas locales? | Dejarlas en local, sin publicar |
| D5 | ¿Alinear la `v0.18.1` local con la de GitHub? | Sí, sin tocar la publicada |
| D6 | ¿Arrancar el Oracle 11 del banco para probar el ejemplo? | Sí, y documentarlo solo si pasa |

## Veredicto

| Punto | Veredicto |
|---|---|
| 1. Prueba inestable | `GO` |
| 2. «Primeras filas» | `GO` |
| 3. `_create_flat_sheet` | `GO` |
| 4. Etiquetas | `NO_GO` publicar; `GO_CONDICIONAL` alinear `v0.18.1` en local |
| 5. Ejemplo de Oracle | `GO_CONDICIONAL` |

## Fuentes externas

- [Eventos que lanzan workflows (GitHub)](https://docs.github.com/en/actions/using-workflows/events-that-trigger-workflows): más de tres etiquetas a la vez no generan eventos.
- [API de releases (GitHub)](https://docs.github.com/en/rest/releases/releases): `make_latest` es `true` por defecto.
- [`action.yml` de softprops/action-gh-release](https://github.com/softprops/action-gh-release/blob/v3/action.yml): sin `make_latest`, usa el valor de GitHub.
- [Inicialización de python-oracledb](https://python-oracledb.readthedocs.io/en/stable/user_guide/initialization.html): modos thin y thick.
