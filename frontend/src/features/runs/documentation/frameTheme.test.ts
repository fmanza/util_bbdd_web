import { describe, expect, it } from 'vitest';

import { contrast } from '../../../test/contrast';
import { FRAME_PALETTES, frameBaseStyle, type FrameScheme } from './frameTheme';

describe.each<FrameScheme>(['light', 'dark'])('paleta %s', (scheme) => {
  const p = FRAME_PALETTES[scheme];

  // `HighlightedCode` (fuera de los iframes) usa la misma paleta sobre el fondo de `Code` de Mantine.
  const mantineCode = scheme === 'light' ? '#f8f9fa' : '#1f1f1f';

  it('todo texto cumple AA (4.5:1) sobre el fondo y sobre el fondo del código', () => {
    const texts = {
      text: p.text,
      link: p.link,
      keyword: p.keyword,
      type: p.type,
      string: p.string,
      number: p.number,
      comment: p.comment,
    };
    for (const [name, color] of Object.entries(texts)) {
      for (const background of [p.background, p.codeBackground, mantineCode]) {
        expect(contrast(color, background), `${name} ${color} sobre ${background}`).toBeGreaterThanOrEqual(
          4.5,
        );
      }
    }
    expect(contrast(p.text, p.buttonBackground)).toBeGreaterThanOrEqual(4.5);
  });

  it('el foco del botón «Copiar» (color del enlace) cumple 3:1 sobre el fondo', () => {
    expect(contrast(p.link, p.background)).toBeGreaterThanOrEqual(3);
  });

  it('los estilos declaran el esquema y el fondo del documento', () => {
    const style = frameBaseStyle(scheme);
    expect(style).toContain(`color-scheme:${scheme}`);
    expect(style).toContain(`background:${p.background}`);
    expect(style).toContain(`color:${p.text}`);
  });
});
