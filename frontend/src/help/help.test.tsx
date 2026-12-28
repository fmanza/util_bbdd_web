import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { session, stubApi, USER } from '../test/api';
import { renderRoute } from '../test/render';
import { fold, searchHelp } from './helpSearch';
import { helpSections } from './pages';

const HEALTH = { status: 'ok', version: '2.7.0', util_bbdd_version: '5.10.0', database: 'ok', worker: 'ok' };
const page = (total: number) => ({ body: { items: [], total } });

/** Sesión de usuario con lo que piden el inicio («Primeros pasos») y la lista de conexiones. */
function stubHome({ connections = 0, projects = 0, runs = 0, succeeded = 0 } = {}) {
  return stubApi({
    ...session(USER),
    'GET /api/health': { body: HEALTH },
    'GET /api/v1/connections': page(connections),
    'GET /api/v1/projects': page(projects),
    'GET /api/v1/runs': (request: Request) =>
      page(new URL(request.url).searchParams.get('status') === 'succeeded' ? succeeded : runs),
  });
}

afterEach(() => window.localStorage.clear());

describe('ayuda contextual (H1)', () => {
  it('F1 abre la ayuda de la pantalla y sus enlaces navegan dentro de la ayuda', async () => {
    stubHome();
    const user = userEvent.setup();
    renderRoute('/connections');
    await screen.findByRole('button', { name: 'Abrir la ayuda de esta pantalla' });

    fireEvent.keyDown(window, { key: 'F1' });
    const drawer = await screen.findByRole('dialog', { name: 'Ayuda' });
    expect(
      await within(drawer).findByRole('heading', { name: 'Conexiones y motores', level: 1 }),
    ).toBeInTheDocument();

    // «Explorador y SQL» no está enlazada desde aquí: se va a «Primeros pasos» por el botón del centro de ayuda.
    await user.click(within(drawer).getByRole('button', { name: 'Abrir en el centro de ayuda' }));
    expect(await screen.findByRole('navigation', { name: 'Índice de la ayuda' })).toBeInTheDocument();
  });

  it('«?» abre la ayuda salvo mientras se escribe en un campo', async () => {
    stubHome();
    renderRoute('/');
    await screen.findByRole('heading', { name: 'Primeros pasos' });

    const search = document.createElement('input');
    document.body.append(search);
    fireEvent.keyDown(search, { key: '?' });
    expect(screen.queryByRole('dialog', { name: 'Ayuda' })).not.toBeInTheDocument();
    search.remove();

    fireEvent.keyDown(window, { key: '?' });
    const drawer = await screen.findByRole('dialog', { name: 'Ayuda' });
    expect(
      await within(drawer).findByRole('heading', { name: 'Primeros pasos', level: 1 }),
    ).toBeInTheDocument();
    // Un enlace `pagina.md` lleva a esa página dentro del panel.
    fireEvent.click(within(drawer).getAllByRole('link', { name: 'Conexiones' })[0] as HTMLElement);
    expect(
      await within(drawer).findByRole('heading', { name: 'Conexiones y motores', level: 1 }),
    ).toBeInTheDocument();
  });
});

describe('anclas de la ayuda', () => {
  it('todas sobreviven al saneado, también «target» (DOMPurify quita ese id sin prefijo)', async () => {
    stubHome();
    renderRoute('/help?page=comparacion#target');
    expect(
      await screen.findByRole('heading', { name: 'Comparación de esquemas', level: 1 }),
    ).toBeInTheDocument();
    for (const anchor of ['source', 'target', 'scope', 'reports', 'resultado']) {
      expect(document.querySelector(`[id="help-${anchor}"]`), anchor).not.toBeNull();
    }
  });
});

describe('centro de ayuda (H2)', () => {
  it('índice por grupos, búsqueda sin tildes y asistente «¿Qué operación necesito?»', async () => {
    stubHome();
    const user = userEvent.setup();
    renderRoute('/help?page=volcado');

    const index = await screen.findByRole('navigation', { name: 'Índice de la ayuda' });
    expect(within(index).getByRole('group', { name: 'Operaciones' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Volcado de datos', level: 1 })).toBeInTheDocument();

    await user.type(
      within(index).getByRole('textbox', { name: 'Buscar en la ayuda' }),
      'migracion modo seco',
    );
    const results = await within(index).findByRole('list', { name: 'Resultados de la búsqueda' });
    const first = within(results).getAllByRole('button')[0] as HTMLElement;
    // En una lista solo hay elementos de lista: el recuento va fuera.
    expect([...results.children].every((el) => el.getAttribute('role') === 'listitem')).toBe(true);
    expect(first.textContent).toMatch(/Plan de migración DDL/);
    await user.click(first);
    expect(
      await screen.findByRole('heading', { name: 'Plan de migración DDL', level: 1 }),
    ).toBeInTheDocument();

    await user.clear(within(index).getByRole('textbox', { name: 'Buscar en la ayuda' }));
    await user.click(within(index).getByRole('button', { name: '¿Qué operación necesito?' }));
    await user.click(await screen.findByRole('radio', { name: 'Copiar filas de una base de datos a otra' }));
    expect(screen.getByText(/Primero una vista previa \(orden de carga, avisos\)/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ir a Proyectos' })).toHaveAttribute('href', '/projects');
  });
});

describe('primeros pasos (H5)', () => {
  it('marca los pasos hechos, se oculta y desaparece al completarlos', async () => {
    stubHome({ connections: 2, projects: 1 });
    const user = userEvent.setup();
    const { unmount } = renderRoute('/');

    const card = await screen.findByRole('region', { name: 'Primeros pasos' });
    const step = (text: RegExp) => within(card).getByText(text).closest('li')?.textContent ?? '';
    expect(step(/Crea una conexión y pruébala/)).toMatch(/\(hecho\)/);
    expect(step(/Lanza una ejecución/)).toMatch(/\(pendiente\)/);
    expect(within(card).getByRole('link', { name: 'Ver ejecuciones' })).toHaveAttribute('href', '/runs');
    await user.click(within(card).getByRole('button', { name: 'Ocultar' }));
    expect(screen.queryByRole('region', { name: 'Primeros pasos' })).not.toBeInTheDocument();
    unmount();

    window.localStorage.clear();
    stubHome({ connections: 1, projects: 1, runs: 3, succeeded: 1 });
    renderRoute('/');
    await screen.findByRole('heading', { name: 'Inicio' });
    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Primeros pasos' })).not.toBeInTheDocument(),
    );
  });
});

describe('buscador de la ayuda', () => {
  it('trocea por secciones con su ancla y busca sin tildes', () => {
    const sections = helpSections('# Página\n\nIntro.\n\n<a id="uno"></a>\n## Migración\n\nModo **seco**.\n');
    expect(sections.map((s) => [s.anchor, s.title])).toEqual([
      [undefined, 'Página'],
      ['uno', 'Migración'],
    ]);
    expect(fold('Migración DDL')).toBe('migracion ddl');
    const results = searchHelp(
      [{ slug: 'migracion', group: 'operations', title: 'Página', sections }],
      'migracion seco',
    );
    expect(results).toEqual([
      expect.objectContaining({ slug: 'migracion', anchor: 'uno', section: 'Migración' }),
    ]);
  });
});
