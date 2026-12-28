import { Alert, Badge, Card, Group, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { byCategory } from './readiness';
import { useReadinessChecks } from './useEngines';

/**
 * «Preparar la base de datos»: qué revisa el readiness del motor y por qué (`readiness_catalog` de util_bbdd 8.0.0),
 * sin conexión, para que el DBA deje el servidor listo antes de crear la conexión.
 */
export function PrepareDatabase({ dbType }: { dbType: string }) {
  const { t } = useTranslation();
  const checks = useReadinessChecks(dbType);

  return (
    <Stack gap="xs">
      <Title order={3}>{t('engines.prepare.title')}</Title>
      <Text size="sm" c="dimmed">
        {t('engines.prepare.intro')}
      </Text>
      {checks.isError && <ErrorAlert error={checks.error} />}
      {checks.isPending && <Loading size="sm" />}
      {checks.data?.length === 0 && <Alert color="gray">{t('engines.prepare.empty')}</Alert>}
      {checks.data &&
        byCategory(checks.data).map(([category, items]) => (
          <Stack key={category} gap="xs">
            <Title order={4}>{t(`readiness.categories.${category}`)}</Title>
            {items.map((check) => (
              <Card key={check.id} withBorder padding="sm">
                <Text fw={500}>{check.what}</Text>
                <Text size="sm" c="dimmed">
                  {check.why}
                </Text>
                <Group gap={6} mt={6}>
                  {check.privilege && (
                    <Badge color="orange" variant="light">
                      {t('engines.prepare.privilege', { privilege: check.privilege })}
                    </Badge>
                  )}
                  <Badge color="gray" variant="outline">
                    {check.dynamic ? t('engines.prepare.dynamic') : t('engines.prepare.static')}
                  </Badge>
                  {check.min_version && (
                    <Badge color="gray" variant="outline">
                      {t('engines.prepare.minVersion', { version: check.min_version })}
                    </Badge>
                  )}
                  {check.purposes.map((purpose) => (
                    <Badge key={purpose} variant="light">
                      {t(`readiness.purposes.${purpose}`)}
                    </Badge>
                  ))}
                </Group>
              </Card>
            ))}
          </Stack>
        ))}
    </Stack>
  );
}
