import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, callsTo, session, stubApi, USER } from '../../test/api';
import { renderRoute } from '../../test/render';
import type { ApiToken } from './useTokens';

const URL = '/api/v1/auth/me/tokens';
const TOKEN: ApiToken = {
  id: 4,
  name: 'CI nocturno',
  prefix: 'Ab3dEf7h',
  scopes: ['runs:read'],
  created_at: '2026-12-22T08:00:00Z',
  expires_at: '2099-01-01T08:00:00Z',
  last_used_at: null,
};
const list = (items: ApiToken[]) => ({ body: { items, max_tokens: 10, max_days: 365 } });

describe('Tokens de API', () => {
  it('crea un token y enseña el secreto una sola vez', async () => {
    const secret = 'ubw_pat_Ab3dEf7hXXXX';
    const fetchMock = stubApi({
      ...session(ADMIN),
      [`GET ${URL}`]: list([]),
      [`POST ${URL}`]: { status: 201, body: { ...TOKEN, token: secret } },
    });
    const user = userEvent.setup();

    renderRoute('/account/tokens');
    expect(await screen.findByText('No tienes tokens de API.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Nuevo token' }));
    const dialog = await screen.findByRole('dialog', { name: 'Nuevo token' });
    expect(within(dialog).getByRole('button', { name: 'Crear token' })).toBeDisabled();
    await user.type(within(dialog).getByRole('textbox', { name: 'Nombre' }), 'CI nocturno');
    await user.click(within(dialog).getByRole('checkbox', { name: 'Lanzar ejecuciones' }));
    expect(within(dialog).getByRole('button', { name: 'Crear token' })).toBeDisabled();
    await user.type(within(dialog).getByLabelText('Tu contraseña'), 'mi-frase-de-paso');
    await user.click(within(dialog).getByRole('button', { name: 'Crear token' }));

    // El formulario desaparece con el foco dentro: pasa al secreto, que solo se ve esta vez.
    const field = await screen.findByRole('textbox', { name: 'Token' });
    expect(field).toHaveTextContent(secret);
    await waitFor(() => expect(field).toHaveFocus());
    expect(await callsTo(fetchMock, 'POST', URL)[0]?.json()).toEqual({
      name: 'CI nocturno',
      scopes: ['runs:read', 'runs:launch'],
      expires_in_days: 90,
      current_password: 'mi-frase-de-paso',
    });
    await user.click(screen.getByRole('button', { name: 'Ya lo he guardado' }));
    await waitFor(() => expect(screen.queryByText(secret)).not.toBeInTheDocument());
  });

  it('revoca un token propio tras confirmarlo y marca los caducados', async () => {
    const old = { ...TOKEN, id: 5, name: 'Viejo', expires_at: '2020-01-01T00:00:00Z' };
    const fetchMock = stubApi({
      ...session(ADMIN),
      [`GET ${URL}`]: list([TOKEN, old]),
      [`DELETE ${URL}/4`]: { status: 204 },
    });
    const user = userEvent.setup();

    renderRoute('/account/tokens');
    expect(await screen.findByText('ubw_pat_Ab3dEf7h…', { selector: 'tr:nth-child(1) code' })).toBeVisible();
    expect(screen.getByText('Caducado')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Revocar el token CI nocturno' }));
    const dialog = await screen.findByRole('dialog', { name: 'Revocar token' });
    expect(callsTo(fetchMock, 'DELETE', `${URL}/4`)).toHaveLength(0);
    await user.click(within(dialog).getByRole('button', { name: 'Revocar' }));
    await waitFor(() => expect(callsTo(fetchMock, 'DELETE', `${URL}/4`)).toHaveLength(1));
  });

  it('sin permiso lo explica, sin botón ni entrada de menú', async () => {
    stubApi({ ...session(USER), [`GET ${URL}`]: list([]) });

    renderRoute('/account/tokens');
    expect(await screen.findByText(/Tu rol no permite crear tokens/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Nuevo token' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Tokens de API' })).not.toBeInTheDocument();
  });
});
