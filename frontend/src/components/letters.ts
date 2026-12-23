// Letras de los índices por nombre: la misma regla que `index_letter` de util_bbdd (`_slugs.py`), para que la web y la
// documentación Markdown agrupen igual.

/** Con más nombres que estos, la lista ofrece letras. */
export const LETTER_THRESHOLD = 40;
/** Grupo de los nombres que no empiezan por letra latina ni dígito (clave; el texto se traduce). */
export const OTHER_LETTER = 'otros';
const DIGITS = '0-9';

/** Letra del índice de un nombre: `a`-`z` sin tildes, `0-9` u `otros`. */
export function indexLetter(name: string): string {
  const [first = ''] = name.trim();
  const ascii = [...first.normalize('NFKD')].find((char) => char <= '\x7f')?.toLowerCase() ?? '';
  if (/^[a-z]$/.test(ascii)) return ascii;
  return /^\d$/.test(ascii) ? DIGITS : OTHER_LETTER;
}

const rank = (letter: string) => (letter === OTHER_LETTER ? 2 : letter === DIGITS ? 1 : 0);

/** Elementos por letra, en el orden de util_bbdd: alfabeto, `0-9` y `otros`. */
export function groupByLetter<T>(items: readonly T[], label: (item: T) => string): Map<string, T[]> {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    const letter = indexLetter(label(item));
    const group = groups.get(letter);
    if (group) group.push(item);
    else groups.set(letter, [item]);
  }
  return new Map([...groups].sort(([a], [b]) => rank(a) - rank(b) || (a < b ? -1 : 1)));
}
