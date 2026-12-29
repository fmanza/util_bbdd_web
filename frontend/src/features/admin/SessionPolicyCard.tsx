import { Button, Card, Center, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { isIncomplete, type PendingNumber } from './pendingNumber';
import { SettingNumberField, type SettingSpec } from './SettingNumberField';
import { type SessionPolicy, useSessionPolicy, useUpdateSessionPolicy } from './useAdmin';

type PolicyKey = keyof SessionPolicy;

/** Rangos de la web (ADR-018): más estrictos que los de las variables donde ASVS lo pide. */
const SPECS: SettingSpec<PolicyKey>[] = [
  { key: 'session_idle_minutes', env: 'UBW_SESSION_IDLE_MINUTES', min: 5, max: 1440, suffix: ' min' },
  { key: 'session_absolute_hours', env: 'UBW_SESSION_ABSOLUTE_HOURS', min: 1, max: 720, suffix: ' h' },
  { key: 'login_max_attempts', env: 'UBW_LOGIN_MAX_ATTEMPTS', min: 3, max: 20 },
  { key: 'login_lockout_minutes', env: 'UBW_LOGIN_LOCKOUT_MINUTES', min: 1, max: 1440, suffix: ' min' },
  { key: 'password_min_length', env: 'UBW_PASSWORD_MIN_LENGTH', min: 12, max: 128 },
];

function PolicyForm({ policy }: { policy: SessionPolicy }) {
  const { t } = useTranslation();
  const update = useUpdateSessionPolicy();
  const [draft, setDraft] = useState<Partial<Record<PolicyKey, PendingNumber>>>({});
  const [saved, setSaved] = useState(false);
  const dirty = Object.keys(draft).length > 0;

  return (
    <Stack>
      {update.isError && <ErrorAlert error={update.error} />}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {SPECS.map((spec) => (
          <SettingNumberField
            key={spec.key}
            label={t(`admin.sessionPolicy.fields.${spec.key}`)}
            help={t(`admin.sessionPolicy.help.${spec.key}`)}
            setting={policy[spec.key]}
            pending={draft[spec.key]}
            env={spec.env}
            min={spec.min}
            max={spec.max}
            suffix={spec.suffix}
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
            {t('admin.sessionPolicy.saved')}
          </Text>
        )}
        <Button variant="default" disabled={!dirty} onClick={() => setDraft({})}>
          {t('common.cancel')}
        </Button>
        <Button
          disabled={!dirty || isIncomplete(draft)}
          loading={update.isPending}
          onClick={() =>
            update.mutate(draft as Partial<Record<PolicyKey, number | null>>, {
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

/** Política de sesión y contraseñas en *Administración → Sesiones* (permiso `sessions.manage`, ADR-018). */
export function SessionPolicyCard() {
  const { t } = useTranslation();
  const titleId = useId();
  const policy = useSessionPolicy();
  return (
    <Card withBorder component="section" aria-labelledby={titleId}>
      <Stack>
        <Title order={3} id={titleId}>
          {t('admin.sessionPolicy.title')}
        </Title>
        <Text size="sm" c="dimmed">
          {t('admin.sessionPolicy.intro')}
        </Text>
        {policy.isPending && (
          <Center>
            <Loading />
          </Center>
        )}
        {policy.isError && <ErrorAlert error={policy.error} />}
        {policy.data && <PolicyForm policy={policy.data} />}
      </Stack>
    </Card>
  );
}
