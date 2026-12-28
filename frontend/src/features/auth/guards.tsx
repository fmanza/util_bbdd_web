import { Center } from '@mantine/core';
import { Navigate, Outlet, useLocation } from 'react-router';

import { adminPermission } from '../../app/navigation';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { NoPermission } from '../../components/NoPermission';
import { can, useMe } from './useAuth';

/** Rutas con sesión: sin ella redirige a `/login?next=<ruta actual>`. */
export function RequireAuth() {
  const location = useLocation();
  const { data: me, isPending, error } = useMe();

  if (isPending) {
    return (
      <Center h="100vh">
        <Loading />
      </Center>
    );
  }
  // Con el usuario ya cargado, un refresco fallido no desmonta la aplicación (se perdería lo escrito en la página).
  if (error && me === undefined) {
    return <ErrorAlert error={error} m="md" />;
  }
  if (!me) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }
  return <Outlet />;
}

/** Rutas de administración: cada una exige el permiso de su entrada del menú (ADR-014); sin él, «sin permiso». */
export function RequireAdmin() {
  const { data: me } = useMe();
  const { pathname } = useLocation();
  const permission = adminPermission(pathname);
  return permission && can(me, permission) ? <Outlet /> : <NoPermission />;
}
