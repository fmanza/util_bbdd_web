// Colores del tema con contraste WCAG 2.2 AA (1.4.3 y 1.4.11), en claro y en oscuro. La paleta por defecto de Mantine no
// llega: texto atenuado, errores de campo, placeholders, bordes de los controles y badges. `theme.test.tsx` calcula los
// ratios sobre los fondos reales.

import { type CSSVariablesResolver, darken } from '@mantine/core';

/** Tonos de un color en claro: relleno (con texto blanco) y texto (sobre blanco y sobre su propio fondo claro). */
interface Tone {
  filled: string;
  text: string;
}

const TONES: Record<string, Tone> = {
  // El azul es el primario: su relleno sale de `primaryShade`.
  blue: { filled: '#1971c2', text: '#155a9a' },
  red: { filled: '#c92a2a', text: '#b02525' },
  green: { filled: '#237032', text: '#237032' },
  teal: { filled: '#087f5b', text: '#066649' },
  orange: { filled: '#b8430f', text: '#a33a0c' },
  yellow: { filled: '#a35200', text: '#874500' },
  gray: { filled: '#495057', text: '#343a40' },
};

const LIGHT = {
  // `dimmed` se usa también sobre filas alternas, tarjetas elegidas y avisos.
  '--mantine-color-dimmed': '#5c636a',
  '--mantine-color-placeholder': '#5c636a',
  '--mantine-color-error': '#c92a2a',
  '--ubw-control-border': '#868e96',
  '--ubw-focus': '#1971c2',
};

const DARK = {
  '--mantine-color-dimmed': '#adadad',
  '--mantine-color-placeholder': '#a3a3a3',
  '--mantine-color-error': '#ff8787',
  // Tono 3: el 4 se queda en 4,2:1 sobre una fila con el ratón encima.
  '--mantine-color-grape-text': '#e599f7',
  '--mantine-color-grape-outline': '#e599f7',
  '--ubw-control-border': '#828282',
  '--ubw-focus': '#4dabf7',
};

/** Variables CSS que sustituyen a las de Mantine (`cssVariablesResolver` del proveedor). */
export const cssVariablesResolver: CSSVariablesResolver = () => {
  const light: Record<string, string> = { ...LIGHT };
  const dark: Record<string, string> = { ...DARK };
  for (const [color, { filled, text }] of Object.entries(TONES)) {
    const name = `--mantine-color-${color}`;
    light[`${name}-filled`] = filled;
    light[`${name}-filled-hover`] = darken(filled, 0.1);
    light[`${name}-text`] = text;
    light[`${name}-outline`] = text;
    light[`${name}-light-color`] = text;
    // En oscuro solo falla el relleno: el texto usa el tono 4 y las variantes claras, el 0.
    dark[`${name}-filled`] = filled;
    dark[`${name}-filled-hover`] = darken(filled, 0.1);
  }
  return { variables: {}, light, dark };
};
