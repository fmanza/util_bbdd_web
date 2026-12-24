import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ADMIN, session, stubApi, USER } from '../../test/api';
import { expectReachable, MAX_PAINTED, names, painted, SIZES } from '../../test/bigLists';
import { CONNECTION } from '../../test/fixtures';
import { PROJECT } from '../../test/fixtures_runs';
import { renderRoute } from '../../test/render';

const BASE = '/api/v1/connections/7';

async function openExplorer(n: number, tables = names(n)) {
  stubApi({
    ...session(USER),
    [`GET ${BASE}`]: { body: CONNECTION },
    [`GET ${BASE}/metadata/schemas`]: {
      body: { default: 'main', schemas: [{ name: 'main', system: false, cached: true }] },
    },
    [`GET ${BASE}/metadata/schemas/main`]: {
      body: {
        engine: 'sqlite',
        schema_name: 'main',
        database: null,
        fetched_at: '2026-10-22T08:00:00Z',
        size_bytes: 1000,
        tables: tables.map((name) => ({ name, comment: null, columns: 3 })),
        views: tables.map((name) => ({ name: `V_${name}`, comment: null, materialized: false })),
        routines: tables.map((name) => ({ name: `R_${name}`, kind: 'function', comment: null })),
      },
    },
  });
  renderRoute('/connections/7/explore');
  await screen.findByText(`Tablas (${tables.length})`);
  return screen.getByTestId('explorer-layout');
}

describe('explorador con muchas tablas (V1)', () => {
  it.each(SIZES)('con %i tablas, vistas y rutinas pinta como mucho 100 y se llega a la última', async (n) => {
    const layout = await openExplorer(n);
    // Los tres grupos abiertos: el peor caso.
    fireEvent.click(screen.getByText(`Vistas (${n})`));
    fireEvent.click(screen.getByText(`Rutinas (${n})`));

    expect(painted(layout)).toBeLessThanOrEqual(MAX_PAINTED);
    const last = names(n).at(-1);
    if (last) {
      await expectReachable(layout, last, { search: 'Filtrar objetos' });
      await expectReachable(layout, `V_${last}`, { search: 'Filtrar objetos' });
    }
  });

  it('con más de 40 tablas hay letras, como en la librería, y la letra se reparte en páginas', async () => {
    const layout = await openExplorer(0, [...names(600), 'Árbol', 'almacen', '9_COPIA', '1_COPIA', '_tmp']);

    const letters = within(layout).getAllByRole('group', { name: 'Letra inicial' })[0] as HTMLElement;
    expect(
      within(letters)
        .getAllByRole('button')
        .map((b) => b.textContent),
    ).toEqual(['A', 'M', '0-9', 'Otros']);
    expect(within(letters).getByRole('button', { name: 'A' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(layout).getByText('Árbol')).toBeInTheDocument();
    expect(within(layout).getByText('almacen')).toBeInTheDocument();

    fireEvent.click(within(letters).getByRole('button', { name: 'M' }));
    expect(within(layout).getByText('1-30 de 600')).toHaveAttribute('aria-live', 'polite');
    fireEvent.click(within(layout).getByRole('button', { name: 'Página siguiente de la lista' }));
    expect(within(layout).getByText('MVG_TABLA_0031')).toBeInTheDocument();
    expect(within(layout).queryByText('MVG_TABLA_0030')).not.toBeInTheDocument();
  });

  it('con 40 tablas no hay letras', async () => {
    const layout = await openExplorer(40);
    expect(within(layout).queryByRole('group', { name: 'Letra inicial' })).not.toBeInTheDocument();
  });
});

async function runQuery(rows: unknown[][], columns = ['id', 'nombre']) {
  stubApi({
    ...session(ADMIN),
    'GET /api/v1/projects/5': { body: PROJECT },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    'GET /api/v1/projects/5/connections': { body: [] },
    'GET /api/v1/projects/5/sql': {
      body: {
        allowed: true,
        reason: null,
        connections: [
          {
            alias: 'tienda',
            connection_name: 'Tienda',
            db_type: 'sqlite',
            read_only: true,
            supported: true,
            read_only_transaction: true,
          },
        ],
      },
    },
    'POST /api/v1/projects/5/connections/tienda/sql': {
      body: { columns, rows, truncated: false, row_count: rows.length, duration_ms: 4 },
    },
  });
  renderRoute('/projects/5?tab=sql');
  fireEvent.change(await screen.findByRole('textbox', { name: /^Consulta/ }), {
    target: { value: 'SELECT 1' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Ejecutar' }));
  await screen.findByText(new RegExp(`^${rows.length} filas? · 4 ms$`));
  return screen.getByRole('main');
}

describe('resultado de una consulta con muchas filas (V2)', () => {
  it.each(SIZES)('con %i filas pinta como mucho 100 y se llega a la última', async (n) => {
    const main = await runQuery(names(n).map((name, i) => [i, name]));

    expect(painted(main)).toBeLessThanOrEqual(MAX_PAINTED);
    const last = names(n).at(-1);
    if (last) await expectReachable(main, last, { search: 'Buscar en el resultado' });
  });

  it('admite columnas con el mismo nombre y ordena como números los decimales que llegan como texto', async () => {
    const main = await runQuery(
      [
        [1, '9.6'],
        [2, '10.25'],
        [3, null],
        [4, '-3.5'],
        [5, '9.50'],
      ],
      ['id', 'id'],
    );

    const [byId, byTotal] = within(main).getAllByRole('button', { name: 'Ordenar por id' });
    expect(byId).toBeDefined();
    fireEvent.click(byTotal as HTMLElement);
    const cells = () => [...main.querySelectorAll('tbody tr')].map((tr) => tr.lastElementChild?.textContent);
    await waitFor(() => expect(cells()).toEqual(['-3.5', '9.50', '9.6', '10.25', 'NULL']));
  });

  it('descarga el resultado en CSV y avisa de los textos cortados', async () => {
    const main = await runQuery([[1, 'ana']]);
    expect(within(main).getByRole('button', { name: 'CSV de todo (1)' })).toBeInTheDocument();
    expect(within(main).getByText(/2.?000 caracteres.*CSV/)).toBeInTheDocument();
  });
});
