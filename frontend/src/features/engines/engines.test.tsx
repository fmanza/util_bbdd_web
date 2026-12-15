import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { session, stubApi, USER } from '../../test/api';
import { HSQLDB_ENGINE, PG_ENGINE } from '../../test/fixtures';
import { renderRoute } from '../../test/render';

describe('EnginesPage', () => {
  it('muestra la matriz de capacidades y los drivers no instalados', async () => {
    stubApi({ ...session(USER), 'GET /api/v1/engines': { body: [PG_ENGINE, HSQLDB_ENGINE] } });

    renderRoute('/engines');

    const row = (await screen.findByRole('rowheader', { name: 'HSQLDB' })).closest('tr');
    expect(row).not.toBeNull();
    expect(within(row as HTMLElement).getByText(/jaydebeapi · no instalado/)).toBeInTheDocument();
    expect(within(row as HTMLElement).getAllByText('No')).toHaveLength(4);
    expect(screen.getByRole('link', { name: 'PostgreSQL' })).toHaveAttribute('href', '/engines/postgresql');
  });

  it('muestra el error de la API', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/engines': { status: 500, body: { title: 'Error interno', status: 500 } },
    });

    renderRoute('/engines');

    expect(await screen.findByRole('alert')).toHaveTextContent('Error interno');
  });
});

describe('EngineDetailPage', () => {
  it('muestra la ficha con parámetros, instalación y enlace a nueva conexión', async () => {
    stubApi({ ...session(USER), 'GET /api/v1/engines/postgresql': { body: PG_ENGINE } });

    renderRoute('/engines/postgresql');

    expect(await screen.findByRole('heading', { name: 'PostgreSQL' })).toBeInTheDocument();
    expect(screen.getByText('pip install psycopg')).toBeInTheDocument();
    expect(screen.getByText('tls_mode')).toBeInTheDocument();
    // util_bbdd 8 (W-16.1): etiqueta y ayuda en el idioma del usuario y valores admitidos.
    expect(screen.getByText('Modo TLS')).toBeInTheDocument();
    expect(screen.getByText('Cifrado de la conexión')).toBeInTheDocument();
    expect(
      screen.getByText(/string \(disable, prefer, require, verify-ca, verify-full\)/),
    ).toBeInTheDocument();
    expect(screen.getByText('secreto')).toBeInTheDocument();
    // Nombre (con sus etiquetas), tipo y «Por defecto» completos, sin partir.
    expect(screen.getByRole('columnheader', { name: 'Tipo' })).toHaveStyle({ whiteSpace: 'nowrap' });
    expect(screen.getByText('tls_mode').closest('td')).toHaveStyle({ whiteSpace: 'nowrap' });
    expect(screen.getByRole('columnheader', { name: 'Por defecto' })).toHaveStyle({ whiteSpace: 'nowrap' });
    expect(screen.getByRole('link', { name: 'Nueva conexión con este motor' })).toHaveAttribute(
      'href',
      '/connections/new?db_type=postgresql',
    );
  });

  it('muestra las operaciones que admite el motor (matriz de util_bbdd)', async () => {
    stubApi({ ...session(USER), 'GET /api/v1/engines/hsqldb': { body: HSQLDB_ENGINE } });

    renderRoute('/engines/hsqldb');

    const operations = await screen.findByRole('table', { name: 'Operaciones que admite' });
    const answer = (label: string) =>
      within(
        within(operations).getByRole('rowheader', { name: label }).closest('tr') as HTMLElement,
      ).getByText(/^(Sí|No)$/).textContent;
    expect(answer('Documentación')).toBe('Sí');
    expect(answer('Comparación de esquemas')).toBe('No');
    expect(answer('Carga bulk')).toBe('No');
    expect(within(operations).getAllByRole('row')).toHaveLength(10);
  });

  it('motor desconocido muestra el 404 de la API', async () => {
    stubApi({
      ...session(USER),
      'GET /api/v1/engines/db2': { status: 404, body: { title: 'Motor no encontrado', status: 404 } },
    });

    renderRoute('/engines/db2');

    expect(await screen.findByRole('alert')).toHaveTextContent('Motor no encontrado');
  });
});
