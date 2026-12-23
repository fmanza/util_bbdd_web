import { describe, expect, it } from 'vitest';

import { groupByLetter, indexLetter } from './letters';

describe('letras de los índices (la regla de `index_letter`, util_bbdd)', () => {
  // Los casos de `tests/unit/test_doc_markdown_text.py::test_index_letter` de util_bbdd.
  it.each([
    ['Árbol', 'a'],
    ['ñandu', 'n'],
    ['9x', '0-9'],
    ['_x', 'otros'],
    ['日本', 'otros'],
  ])('%s → %s', (name, letter) => {
    expect(indexLetter(name)).toBe(letter);
  });

  it.each([
    ['Á', 'a'],
    ['A', 'a'],
    ['a', 'a'],
    ['  Zeta', 'z'],
    ['', 'otros'],
    ['   ', 'otros'],
    ['ﬁn', 'f'],
    ['²', '0-9'],
    ['𝐀bc', 'a'],
    ['ß', 'otros'],
    ['"x"', 'otros'],
  ])('«%s» → %s, como Python', (name, letter) => {
    expect(indexLetter(name)).toBe(letter);
  });

  it('agrupa en el orden de la librería: alfabeto, 0-9 y otros', () => {
    const groups = groupByLetter(['_x', '9a', 'b2', 'Á', 'B1', '1a', 'a'], (name) => name);
    expect([...groups]).toEqual([
      ['a', ['Á', 'a']],
      ['b', ['b2', 'B1']],
      ['0-9', ['9a', '1a']],
      ['otros', ['_x']],
    ]);
  });
});
