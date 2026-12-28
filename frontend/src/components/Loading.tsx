import { Box, Loader, type MantineSize, VisuallyHidden } from '@mantine/core';
import { useTranslation } from 'react-i18next';

/**
 * Indicador de carga con texto para lectores de pantalla (WCAG 4.1.3): el `Loader` de Mantine no tiene rol y su
 * `aria-label` no se expone.
 */
export function Loading({ size, label }: { size?: MantineSize; label?: string }) {
  const { t } = useTranslation();
  return (
    <Box role="status" display="inline-flex">
      <Loader {...(size ? { size } : {})} aria-hidden />
      <VisuallyHidden>{label ?? t('common.loading')}</VisuallyHidden>
    </Box>
  );
}
