// Badges de estado en tablas y listas de resultados (ADR-016, regla 6): nunca se recortan. La etiqueta del Badge de
// Mantine lleva `overflow: hidden`; dentro de una tabla su ancho mínimo pasa a 0 y el navegador la corta
// («INFORMACI…») aunque la celda no parta líneas.

import type { BadgeProps } from '@mantine/core';

export const NO_CLIP_BADGE: Pick<BadgeProps, 'styles'> = {
  styles: {
    root: { flexShrink: 0, overflow: 'visible', maxWidth: 'none' },
    label: { overflow: 'visible', textOverflow: 'clip' },
  },
};
