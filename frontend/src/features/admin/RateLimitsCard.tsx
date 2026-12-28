import { Alert, Button, Card, Center, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { isIncomplete, type PendingNumber } from './pendingNumber';
import { SettingNumberField, type SettingSpec } from './SettingNumberField';
import { type RateLimits, useRateLimits, useUpdateRateLimits } from './useAdmin';

type LimitKey = Exclude<keyof RateLimits, 'enabled'>;

/** Rangos de la web (ADR-018): por abajo, para no dejar la SPA en 429; por arriba, para frenar la fuerza bruta. */
const SPECS: SettingSpec<LimitKey>[] = [
  { key: 'rate_limit_api_per_minute', env: 'UBW_RATE_LIMIT_API_PER_MINUTE', min: 120, max: 6000 },
  { key: 'rate_limit_anonymous_per_minute', env: 'UBW_RATE_LIMIT_ANONYMOUS_PER_MINUTE', min: 60, max: 3000 },
  { key: 'rate_limit_login_per_minute', env: 'UBW_RATE_LIMIT_LOGIN_PER_MINUTE', min: 5, max: 60 },
  { key: 'rate_limit_login_failures', env: 'UBW_RATE_LIMIT_LOGIN_FAILURES', min: 3, max: 50 },
  { key: 'rate_limit_uploads_per_hour', env: 'UBW_RATE_LIMIT_UPLOADS_PER_HOUR', min: 10, max: 1000 },
];

function LimitsForm({ limits }: { limits: RateLimits }) {
  const { t } = useTranslation();
  const update = useUpdateRateLimits();
  const [draft, setDraft] = useState<Partial<Record<LimitKey, PendingNumber>>>({});
  const [saved, setSaved] = useState(false);
  const dirty = Object.keys(draft).length > 0;

  return (
    <Stack>
      {!limits.enabled && (
        <Alert color="yellow" role="status">
          {t('admin.rateLimits.disabled')}
        </Alert>
      )}
      {update.isError && <ErrorAlert error={update.error} />}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {SPECS.map((spec) => (
          <SettingNumberField
            key={spec.key}
            label={t(`admin.rateLimits.fields.${spec.key}`)}
            help={t(`admin.rateLimits.help.${spec.key}`)}
            setting={limits[spec.key]}
            pending={draft[spec.key]}
            env={spec.env}
            min={spec.min}
            max={spec.max}
            onChange={(next) => {
              setSaved(false);
              setDraft({ ...draft, [spec.key]: next });
            }}
          />
        ))}
      </SimpleGrid>
      <Group justify="flex-end">
        {saved && (
          <Text size="sm" c="dimmed" role="status">
            {t('admin.rateLimits.saved')}
          </Text>
        )}
        <Button variant="default" disabled={!dirty} onClick={() => setDraft({})}>
          {t('common.cancel')}
        </Button>
        <Button
          disabled={!dirty || isIncomplete(draft)}
          loading={update.isPending}
          onClick={() =>
            update.mutate(draft as Partial<Record<LimitKey, number | null>>, {
              onSuccess: () => {
                setDraft({});
                setSaved(true);
              },
            })
          }
        >
          {t('common.save')}
        </Button>
      </Group>
    </Stack>
  );
}

/** Límites de peticiones en *Administración → Sesiones* (permiso `sessions.manage`, ADR-018). */
export function RateLimitsCard() {
  const { t } = useTranslation();
  const titleId = useId();
  const limits = useRateLimits();
  return (
    <Card withBorder component="section" aria-labelledby={titleId}>
      <Stack>
        <Title order={3} id={titleId}>
          {t('admin.rateLimits.title')}
        </Title>
        <Text size="sm" c="dimmed">
          {t('admin.rateLimits.intro')}
        </Text>
        {limits.isPending && (
          <Center>
            <Loading />
          </Center>
        )}
        {limits.isError && <ErrorAlert error={limits.error} />}
        {limits.data && <LimitsForm limits={limits.data} />}
      </Stack>
    </Card>
  );
}
