import { Alert, DEFAULT_THEME, defaultCssVariablesResolver, mergeMantineTheme } from '@mantine/core';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { contrast } from '../test/contrast';
import { cssVariablesResolver } from './palette';
import { Providers } from './Providers';
import { theme } from './theme';

it('un aviso parte los nombres largos en lugar de recortarlos', () => {
  const name = 'esquema.tabla_de_movimientos_contables_pendientes_de_conciliar';
  render(
    <Providers env="test">
      <Alert title="Avisos">{name}</Alert>
    </Providers>,
  );

  // Estilo en línea del tema: jsdom no maqueta, así que se comprueba la regla y no el ancho.
  expect(screen.getByText(name)).toHaveStyle({ overflowWrap: 'anywhere' });
});

/** Variables CSS que llegan a la página en un tema: las de Mantine con las del proyecto encima. */
function variables(scheme: 'light' | 'dark'): Record<string, string> {
  const merged = mergeMantineTheme(DEFAULT_THEME, theme);
  const [base, own] = [defaultCssVariablesResolver(merged), cssVariablesResolver(merged)];
  return { ...base.variables, ...base[scheme], ...own.variables, ...own[scheme] };
}

// Colores con nombre que usa la aplicación (`color="…"`, `c="…"`).
const COLORS = ['blue', 'red', 'green', 'teal', 'orange', 'yellow', 'gray', 'grape'];

/** Fondos sobre los que se escribe: página, tarjeta y fila alterna, y fila con el ratón encima. */
const SURFACES = {
  light: ['white', 'gray-0', 'gray-1'],
  dark: ['dark-7', 'dark-6', 'dark-5'],
} as const;

describe.each(['light', 'dark'] as const)('contraste del tema %s (WCAG 2.2 AA)', (scheme) => {
  const vars = variables(scheme);
  const color = (name: string): string => {
    const value = vars[name.startsWith('--') ? name : `--mantine-color-${name}`];
    if (value === undefined) throw new Error(`Sin variable ${name}`);
    const reference = /^var\((--[\w-]+)\)$/.exec(value);
    return reference ? color(reference[1] as string) : value;
  };
  const surfaces = SURFACES[scheme];
  const expectRatio = (text: string, background: string, min: number) =>
    expect(
      contrast(color(text), color(background)),
      `${text} ${color(text)} sobre ${background} ${color(background)}`,
    ).toBeGreaterThanOrEqual(min);

  it('texto atenuado, enlaces y texto de color: 4,5:1 sobre página, tarjeta y fila', () => {
    for (const surface of surfaces) {
      expectRatio('text', surface, 4.5);
      expectRatio('dimmed', surface, 4.5);
      expectRatio('anchor', surface, 4.5);
      for (const name of ['red', 'orange', 'blue']) expectRatio(`${name}-text`, surface, 4.5);
    }
  });

  it('error de campo y placeholder: 4,5:1 sobre página y campo', () => {
    for (const surface of surfaces.slice(0, 2)) {
      expectRatio('error', surface, 4.5);
      expectRatio('placeholder', surface, 4.5);
    }
  });

  it.each(COLORS)(
    '%s: 4,5:1 en las variantes light, outline y filled, también con el ratón encima',
    (name) => {
      expectRatio(`${name}-light-color`, `${name}-light`, 4.5);
      expectRatio(`${name}-light-color`, `${name}-light-hover`, 4.5);
      // `subtle`: el mismo texto sin fondo.
      for (const surface of surfaces) {
        expectRatio(`${name}-light-color`, surface, 4.5);
        expectRatio(`${name}-outline`, surface, 4.5);
      }
      expectRatio('white', `${name}-filled`, 4.5);
      expectRatio('white', `${name}-filled-hover`, 4.5);
    },
  );

  it('texto atenuado y enlaces dentro de un aviso de color: 4,5:1', () => {
    // `global.css` cambia ahí los enlaces y, en oscuro, el atenuado (vitest no carga el CSS: lo mide el E2E con axe).
    const dimmed = scheme === 'light' ? 'dimmed' : 'text';
    for (const name of COLORS) {
      expectRatio(dimmed, `${name}-light`, 4.5);
      expectRatio('blue-light-color', `${name}-light`, 4.5);
    }
  });

  it('contorno de foco y borde de los controles: 3:1 sobre página y tarjeta', () => {
    for (const surface of surfaces.slice(0, 2)) {
      expectRatio('--ubw-focus', surface, 3);
      expectRatio('--ubw-control-border', surface, 3);
    }
  });
});
