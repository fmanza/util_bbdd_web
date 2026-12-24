import { act, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { setLanguage } from '../../../i18n';
import { ADMIN, session, stubApi } from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import { FINISHED, MIGRATION_PLAN, PLAN_ID, PLAN_RUN } from '../../../test/fixtures_runs';
import { renderRoute } from '../../../test/render';

describe('idioma de los avisos', () => {
  it('al cambiar el idioma de la interfaz se vuelven a pedir', async () => {
    stubEventSource();
    stubApi({
      ...session(ADMIN),
      [`GET /api/v1/runs/${PLAN_ID}`]: { body: { ...FINISHED, ...PLAN_RUN, id: PLAN_ID, artifacts: [] } },
      [`GET /api/v1/runs/${PLAN_ID}/plan`]: { body: MIGRATION_PLAN },
      'GET /api/v1/projects/5/connections': { body: [] },
      'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
    });
    const languages = () =>
      vi
        .mocked(fetch)
        .mock.calls.map(([request]) => request as Request)
        .filter((request) => request.url.endsWith(`/runs/${PLAN_ID}/plan`))
        .map((request) => request.headers.get('Accept-Language'));

    renderRoute(`/runs/${PLAN_ID}`);
    await screen.findByText('postgresql (public) → mysql');
    expect(languages()).toEqual(['es']);

    await act(() => setLanguage('en'));

    await vi.waitFor(() => expect(languages()).toEqual(['es', 'en']));
  });
});
