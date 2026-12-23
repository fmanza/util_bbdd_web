import { fireEvent, waitFor } from '@testing-library/react';
import { expect } from 'vitest';

/** Tamaños que se prueban en cada pantalla: vacío, uno, en el umbral de las letras, uno más y un schema grande. */
export const SIZES = [0, 1, 40, 41, 600] as const;
/** ADR-016, regla 2: ninguna vista pinta más elementos que estos de golpe. */
export const MAX_PAINTED = 100;

/** `n` nombres con el mismo prefijo: el peor caso para las letras (todas caen en la «M»). */
export const names = (n: number) =>
  Array.from({ length: n }, (_, i) => `MVG_TABLA_${String(i + 1).padStart(4, '0')}`);

/** Elementos de lista, filas y enlaces de lista pintados dentro de `root`. */
export function painted(root: ParentNode): number {
  return root.querySelectorAll('li, tbody tr, .mantine-NavLink-root').length;
}

const has = (root: HTMLElement, text: string) => (root.textContent ?? '').includes(text);

/** El elemento `text` se ve ya, o se llega a él abriendo la lista (`open`) y buscándolo (`search`). */
export async function expectReachable(
  root: HTMLElement,
  text: string,
  { search, open }: { search: string; open?: RegExp },
) {
  if (has(root, text)) return;
  if (open) {
    const button = [...root.querySelectorAll('button')].find((b) => open.test(b.textContent ?? ''));
    expect(button, `«${text}» no se ve y no hay botón para ver el resto`).toBeDefined();
    fireEvent.click(button as HTMLElement);
    expect(painted(root)).toBeLessThanOrEqual(MAX_PAINTED);
  }
  const label = [...root.querySelectorAll('label')].find((l) => l.textContent === search);
  const input = label && root.ownerDocument.getElementById(label.htmlFor);
  expect(input, `«${text}» no se ve y no hay búsqueda «${search}»`).toBeInstanceOf(HTMLInputElement);
  fireEvent.change(input as HTMLInputElement, { target: { value: text } });
  await waitFor(() => expect(has(root, text), `«${text}» no aparece al buscarlo`).toBe(true));
}
