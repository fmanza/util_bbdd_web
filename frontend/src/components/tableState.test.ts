import { describe, expect, it } from 'vitest';

import i18n from '../i18n';
import { type Column, clientRows } from './tableState';

const columns: Column<string>[] = [
  { key: 'name', header: 'Nombre', sortable: true, value: (x) => x, cell: (x) => x },
];
const sorted = (rows: string[]) => clientRows(rows, columns, '', { key: 'name', order: 'asc' });

describe('orden por texto', () => {
  it('ordena los números por su valor y no distingue tildes ni mayúsculas', () => {
    expect(sorted(['t10', 'árbol', 'T2', 'Arca', 'zeta', 'ñu', 'nube'])).toEqual([
      'árbol',
      'Arca',
      'nube',
      'ñu',
      'T2',
      't10',
      'zeta',
    ]);
  });

  it('sigue el idioma de la interfaz, no el del navegador', async () => {
    const names = ['ñu', 'nube', 'nz'];
    expect(sorted(names)).toEqual(['nube', 'nz', 'ñu']);
    await i18n.changeLanguage('en');
    try {
      expect(sorted(names)).toEqual(['ñu', 'nube', 'nz']);
    } finally {
      await i18n.changeLanguage('es');
    }
  });

  it('los iguales conservan su orden y los vacíos van al final', () => {
    expect(sorted(['', 'b', 'Á', 'a'])).toEqual(['Á', 'a', 'b', '']);
  });
});
