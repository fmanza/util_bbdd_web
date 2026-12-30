import { createBrowserRouter, type RouteObject } from 'react-router';

import { ChangePasswordPage } from '../features/auth/ChangePasswordPage';
import { RequireAdmin, RequireAuth } from '../features/auth/guards';
import { LoginPage } from '../features/auth/LoginPage';
import { HomePage } from '../features/health/HomePage';
import { Layout } from './Layout';
import { loadFeatureMessages } from '../i18n';
import { NotFoundPage } from './NotFoundPage';

// `/login` queda fuera del layout; el resto exige sesión. Las secciones de cada fase se añaden como hijas de
// Layout y se cargan con `lazy` para dividir el bundle.
const pages: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        path: '/',
        element: <Layout />,
        children: [
          { index: true, element: <HomePage /> },
          { path: 'account/password', element: <ChangePasswordPage /> },
          {
            path: 'help',
            lazy: async () => ({ Component: (await import('../help/HelpCenterPage')).HelpCenterPage }),
          },
          {
            path: 'account/storage',
            lazy: async () => ({
              Component: (await import('../features/storage/MyStoragePage')).MyStoragePage,
            }),
          },
          {
            path: 'account/tokens',
            lazy: async () => ({
              Component: (await import('../features/tokens/MyTokensPage')).MyTokensPage,
            }),
          },
          {
            path: 'engines',
            lazy: async () => ({ Component: (await import('../features/engines/EnginesPage')).EnginesPage }),
          },
          {
            path: 'engines/:dbType',
            lazy: async () => ({
              Component: (await import('../features/engines/EngineDetailPage')).EngineDetailPage,
            }),
          },
          {
            path: 'projects',
            lazy: async () => ({
              Component: (await import('../features/projects/ProjectsPage')).ProjectsPage,
            }),
          },
          {
            path: 'projects/:projectId',
            lazy: async () => ({
              Component: (await import('../features/projects/ProjectDetailPage')).ProjectDetailPage,
            }),
          },
          {
            path: 'runs',
            lazy: async () => ({
              Component: (await import('../features/runs/RunsPage')).RunsPage,
            }),
          },
          {
            path: 'runs/:runId',
            lazy: async () => ({
              Component: (await import('../features/runs/RunDetailPage')).RunDetailPage,
            }),
          },
          {
            path: 'connections',
            lazy: async () => ({
              Component: (await import('../features/connections/ConnectionsPage')).ConnectionsPage,
            }),
          },
          {
            path: 'connections/new',
            lazy: async () => ({
              Component: (await import('../features/connections/ConnectionFormPage')).NewConnectionPage,
            }),
          },
          {
            path: 'connections/:connectionId',
            lazy: async () => ({
              Component: (await import('../features/connections/ConnectionDetailPage')).ConnectionDetailPage,
            }),
          },
          {
            path: 'connections/:connectionId/explore',
            lazy: async () => ({
              Component: (await import('../features/explorer/ExplorerPage')).ExplorerPage,
            }),
          },
          {
            path: 'connections/:connectionId/edit',
            lazy: async () => ({
              Component: (await import('../features/connections/ConnectionFormPage')).EditConnectionPage,
            }),
          },
          {
            path: 'admin',
            element: <RequireAdmin />,
            children: [
              {
                path: 'users',
                lazy: async () => ({ Component: (await import('../features/admin/UsersPage')).UsersPage }),
              },
              {
                path: 'roles',
                lazy: async () => ({ Component: (await import('../features/admin/RolesPage')).RolesPage }),
              },
              {
                path: 'sessions',
                lazy: async () => ({
                  Component: (await import('../features/admin/SessionsPage')).SessionsPage,
                }),
              },
              {
                path: 'allowlist',
                lazy: async () => ({
                  Component: (await import('../features/admin/AllowlistPage')).AllowlistPage,
                }),
              },
              {
                path: 'queries',
                lazy: async () => ({
                  Component: (await import('../features/admin/QueriesPage')).QueriesPage,
                }),
              },
              {
                path: 'storage',
                lazy: async () => ({
                  Component: (await import('../features/admin/StoragePage')).StoragePage,
                }),
              },
              {
                path: 'runs',
                lazy: async () => ({
                  Component: (await import('../features/admin/RunsAdminPage')).RunsAdminPage,
                }),
              },
              {
                path: 'run-limits',
                lazy: async () => ({
                  Component: (await import('../features/admin/RunLimitsPage')).RunLimitsPage,
                }),
              },
              {
                path: 'server-image',
                lazy: async () => ({
                  Component: (await import('../features/admin/ServerImagePage')).ServerImagePage,
                }),
              },
              {
                path: 'templates',
                lazy: async () => ({
                  Component: (await import('../features/admin/TemplatesPage')).TemplatesPage,
                }),
              },
              {
                path: 'audit',
                lazy: async () => ({ Component: (await import('../features/admin/AuditPage')).AuditPage }),
              },
            ],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
];

/** Cada ruta lazy carga, en paralelo con su código, las traducciones de las pantallas (una sola vez). */
function withMessages(routes: RouteObject[]): RouteObject[] {
  return routes.map((route) => {
    const children = route.children ? { children: withMessages(route.children) } : {};
    const { lazy } = route;
    if (typeof lazy !== 'function') return { ...route, ...children } as RouteObject;
    return {
      ...route,
      ...children,
      lazy: async () => (await Promise.all([lazy(), loadFeatureMessages()]))[0],
    } as RouteObject;
  });
}

export const routes = withMessages(pages);

export const router = createBrowserRouter(routes);
