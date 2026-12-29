import { MantineProvider } from '@mantine/core';
import { type QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { colorSchemeManager } from './colorScheme';
import { cssVariablesResolver } from './palette';
import { createQueryClient } from './queryClient';
import { localizedTheme } from './theme';

interface ProvidersProps {
  children: ReactNode;
  queryClient?: QueryClient;
  /** Clases `hiddenFrom`/`visibleFrom` de Mantine. Las pruebas las desactivan: jsdom 31 evalúa sus `@media` con
   * una ventana de 1024 px y daría por ocultos los controles de móvil. */
  withGlobalClasses?: boolean;
  /** `test` en las pruebas: sin transiciones ni portales. Desde Mantine 9.9.1 el desplegable de un combobox espera a
   * que floating-ui lo posicione, y en jsdom (sin maquetación ni `ResizeObserver`) se quedaría oculto. */
  env?: 'default' | 'test';
}

export function Providers({
  children,
  queryClient,
  withGlobalClasses = true,
  env = 'default',
}: ProvidersProps) {
  const [client] = useState(() => queryClient ?? createQueryClient());
  const { t } = useTranslation();
  const theme = useMemo(() => localizedTheme(t), [t]);
  return (
    <MantineProvider
      theme={theme}
      cssVariablesResolver={cssVariablesResolver}
      defaultColorScheme="auto"
      colorSchemeManager={colorSchemeManager}
      withGlobalClasses={withGlobalClasses}
      env={env}
    >
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    </MantineProvider>
  );
}
