import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';

import { MAX_PAINTED, names, painted, SIZES } from '../test/bigLists';
import { renderWithProviders } from '../test/render';
import { NameList } from './NameList';

const itself = (name: string) => name;

function List({
  items,
  query = '',
  start,
  pageSize,
}: {
  items: string[];
  query?: string;
  start?: string;
  pageSize?: number;
}) {
  const [selected, setSelected] = useState(start);
  return (
    <>
      <button onClick={() => setSelected(items.at(-1))}>enlace</button>
      <NameList
        items={items}
        itemKey={itself}
        itemLabel={itself}
        label="Tablas"
        query={query}
        selectedKey={selected}
        onSelect={setSelected}
        {...(pageSize ? { pageSize } : {})}
      />
    </>
  );
}

const rows = () => screen.queryAllByRole('listitem').map((row) => row.textContent);
const range = () => document.querySelector('[aria-live="polite"]')?.textContent;

describe('NameList', () => {
  it.each(SIZES)('con %i nombres pinta una página y solo pone letras con más de 40', (n) => {
    const { container } = renderWithProviders(<List items={names(n)} />);
    expect(rows()).toHaveLength(Math.min(n, 50));
    expect(painted(container)).toBeLessThanOrEqual(MAX_PAINTED);
    expect(screen.queryAllByRole('group', { name: 'Letra inicial' })).toHaveLength(n > 40 ? 1 : 0);
    // Una lista corta no necesita recuento; la región existe igual para que los cambios se anuncien.
    expect(range()).toBe(n > 40 ? `1-${Math.min(n, 50)} de ${n}` : '');
  });

  it('600 nombres con la misma inicial se reparten en páginas y todos son alcanzables', async () => {
    const user = userEvent.setup();
    renderWithProviders(<List items={names(600)} pageSize={100} />);
    const seen = new Set(rows());
    for (let page = 2; page <= 6; page++) {
      await user.click(screen.getByRole('button', { name: 'Página siguiente de la lista' }));
      rows().forEach((name) => seen.add(name));
    }
    expect(seen.size).toBe(600);
    expect(range()).toBe('501-600 de 600');
  });

  it('al llegar un elemento de fuera se coloca en su letra y su página', async () => {
    const user = userEvent.setup();
    renderWithProviders(<List items={['alfa', ...names(600)]} />);
    expect(rows()).toEqual(['alfa']);

    await user.click(screen.getByText('enlace'));
    expect(screen.getByRole('button', { name: 'M' })).toHaveAttribute('aria-pressed', 'true');
    expect(range()).toBe('551-600 de 600');
    expect(screen.getByRole('button', { name: 'MVG_TABLA_0600' })).toHaveAttribute('aria-current', 'true');

    // Después se puede ir a otra letra, y elegir allí no mueve la lista.
    await user.click(screen.getByRole('button', { name: 'A' }));
    await user.click(screen.getByRole('button', { name: 'alfa' }));
    expect(rows()).toEqual(['alfa']);
  });

  it('al buscar no hay letras, y al borrar la búsqueda se vuelve a la letra elegida', async () => {
    const user = userEvent.setup();
    const items = ['alfa', ...names(600)];
    function Searchable() {
      const [query, setQuery] = useState('');
      const found = items.filter((name) => name.toLowerCase().includes(query));
      return (
        <>
          <input aria-label="q" value={query} onChange={(event) => setQuery(event.currentTarget.value)} />
          <NameList items={found} itemKey={itself} itemLabel={itself} label="Tablas" query={query} />
        </>
      );
    }
    renderWithProviders(<Searchable />);
    await user.click(screen.getByRole('button', { name: 'M' }));
    await user.type(screen.getByRole('textbox', { name: 'q' }), 'tabla');
    expect(screen.queryByRole('group', { name: 'Letra inicial' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Página siguiente de la lista' }));
    expect(range()).toBe('51-100 de 600');
    // Otra búsqueda empieza en la primera página.
    await user.type(screen.getByRole('textbox', { name: 'q' }), '_0');
    expect(range()).toBe('1-50 de 600');
    await user.clear(screen.getByRole('textbox', { name: 'q' }));
    expect(screen.getByRole('button', { name: 'M' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('sin onSelect es una lista de solo lectura', () => {
    renderWithProviders(
      <NameList items={['a']} itemKey={itself} itemLabel={itself} label="Tablas" query="" />,
    );
    expect(within(screen.getByRole('list', { name: 'Tablas' })).queryByRole('button')).toBeNull();
  });
});
