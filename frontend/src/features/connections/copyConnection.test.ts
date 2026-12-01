import { describe, expect, it } from 'vitest';

import { copyName } from './copyConnection';

describe('copyName', () => {
  it('añade el sufijo y numera si ya existe', () => {
    expect(copyName('Ventas', new Set(), 'copia')).toBe('Ventas (copia)');
    expect(copyName('Ventas', new Set(['Ventas (copia)']), 'copia')).toBe('Ventas (copia 2)');
    expect(copyName('Ventas', new Set(['Ventas (copia)', 'Ventas (copia 2)']), 'copia')).toBe(
      'Ventas (copia 3)',
    );
  });

  it('no pasa de 100 caracteres', () => {
    const name = copyName('x'.repeat(100), new Set(), 'copia');
    expect(name).toHaveLength(100);
    expect(name.endsWith(' (copia)')).toBe(true);
  });
});
