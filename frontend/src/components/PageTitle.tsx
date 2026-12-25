import { Title } from '@mantine/core';

import { usePageTitle } from './usePageTitle';

/** Encabezado de una página, que es también el título de la pestaña del navegador (WCAG 2.4.2). */
export function PageTitle({ children }: { children: string }) {
  usePageTitle(children);
  return <Title order={2}>{children}</Title>;
}
