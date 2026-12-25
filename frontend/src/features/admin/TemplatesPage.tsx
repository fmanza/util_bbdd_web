import { Stack } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { PageTitle } from '../../components/PageTitle';
import { TemplatesPanel } from '../templates/TemplatesPanel';

/** Catálogo global de plantillas de documento (solo admins, ADR-011). */
export function TemplatesPage() {
  const { t } = useTranslation();
  return (
    <Stack maw={1100}>
      <PageTitle>{t('templates.title')}</PageTitle>
      <TemplatesPanel scope={{ kind: 'global' }} canEdit />
    </Stack>
  );
}
