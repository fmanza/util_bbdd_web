import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import { createMemoryRouter, RouterProvider } from 'react-router';

import { Providers } from '../app/Providers';
import { createQueryClient } from '../app/queryClient';
import { routes } from '../app/router';

/**
 * Renderiza la aplicación completa en `path` con un QueryClient sin reintentos (el que se pase, para preparar su caché)
 * y devuelve también el `router`, para navegar sin pasar por la interfaz.
 */
export function renderRoute(path: string, queryClient = createQueryClient()) {
  queryClient.setDefaultOptions({ queries: { retry: false } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const view = render(
    <Providers queryClient={queryClient} withGlobalClasses={false} env="test">
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...view, router };
}

export function renderWithProviders(ui: ReactElement) {
  return render(
    <Providers queryClient={createQueryClient()} withGlobalClasses={false} env="test">
      {ui}
    </Providers>,
  );
}
