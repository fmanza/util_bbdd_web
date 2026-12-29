import { Stack } from '@mantine/core';

import { ErrorAlert } from './ErrorAlert';
import { PageTitle } from './PageTitle';

/** Página de un recurso que no se puede cargar: también tiene título y encabezado propios (WCAG 2.4.2). */
export function PageError({ title, error }: { title: string; error: unknown }) {
  return (
    <Stack>
      <PageTitle>{title}</PageTitle>
      <ErrorAlert error={error} />
    </Stack>
  );
}
