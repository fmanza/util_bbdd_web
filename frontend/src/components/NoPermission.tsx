import { Alert } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { usePageTitle } from './usePageTitle';

export function NoPermission() {
  const { t } = useTranslation();
  usePageTitle(t('common.noPermission'));
  return (
    <Alert color="yellow" role="alert" title={t('common.noPermission')}>
      {t('common.noPermissionBody')}
    </Alert>
  );
}
