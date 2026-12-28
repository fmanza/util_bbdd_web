import {
  Alert,
  Badge,
  Button,
  Card,
  Center,
  Group,
  NumberInput,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
  VisuallyHidden,
} from '@mantine/core';
import { type ReactNode, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { PageTitle } from '../../components/PageTitle';
import { guardFocus } from '../../components/focus';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { formatLimit } from '../../components/format';
import { useOperations } from '../runs/useRuns';
import { isIncomplete, type PendingNumber } from './pendingNumber';
import { SettingNumberField, type SettingSpec } from './SettingNumberField';
import {
  type OperationLimit,
  type RunLimits,
  type RunLimitsUpdate,
  useRunLimits,
  useUpdateRunLimits,
} from './useRunLimits';

/** Rangos en minutos (los mismos que valida la API en segundos): de 1 min a 7 días; inactividad hasta 24 h. */
const TIMEOUT_MAX_MIN = 7 * 24 * 60;
const IDLE_MAX_MIN = 24 * 60;

type General = 'timeout' | 'idle_timeout';
type CapacityKey = keyof RunLimits['capacity'];
type ExplorerKey = keyof RunLimits['explorer'];
/** Cambios pendientes (tiempos en segundos): un valor nuevo, `null` (volver al valor por defecto) o texto si el campo
 * está vacío. */
interface Draft {
  general: Partial<Record<General, PendingNumber>>;
  operations: Record<string, PendingNumber>;
  capacity: Partial<Record<CapacityKey, PendingNumber>>;
  explorer: Partial<Record<ExplorerKey, PendingNumber>>;
}
const EMPTY: Draft = { general: {}, operations: {}, capacity: {}, explorer: {} };

/** Capacidad (ADR-018); rangos de la web, más estrechos que los de las variables donde protegen la memoria. */
const CAPACITY: SettingSpec<CapacityKey>[] = [
  { key: 'worker_concurrency', env: 'UBW_WORKER_CONCURRENCY', min: 1, max: 16 },
  { key: 'max_queued_per_user', env: 'UBW_MAX_QUEUED_PER_USER', min: 1, max: 1000 },
  { key: 'graph_workers', env: 'UBW_GRAPH_WORKERS', min: 1, max: 16 },
  { key: 'job_memory_limit_mb', env: 'UBW_JOB_MEMORY_LIMIT_MB', min: 0, max: 262_144, suffix: ' MB' },
];
const EXPLORER: SettingSpec<ExplorerKey>[] = [
  { key: 'query_timeout_seconds', env: 'UBW_QUERY_TIMEOUT_SECONDS', min: 1, max: 600, suffix: ' s' },
  { key: 'query_max_rows', env: 'UBW_QUERY_MAX_ROWS', min: 1, max: 10_000 },
  { key: 'metadata_timeout_seconds', env: 'UBW_METADATA_TIMEOUT_SECONDS', min: 1, max: 1800, suffix: ' s' },
  { key: 'connection_test_timeout', env: 'UBW_CONNECTION_TEST_TIMEOUT', min: 1, max: 120, suffix: ' s' },
];

const toMinutes = (seconds: number | string) =>
  typeof seconds === 'string' ? seconds : Math.max(0, Math.round(seconds / 60));
const toSeconds = (minutes: number | string) => (typeof minutes === 'string' ? minutes : minutes * 60);

/** Límite en texto; nada con el campo vacío. */
const limitText = (seconds: number | string) => (typeof seconds === 'string' ? '' : formatLimit(seconds));

function SettingsCard({ title, children }: { title: string; children: ReactNode }) {
  const titleId = useId();
  return (
    <Card withBorder component="section" aria-labelledby={titleId}>
      <Stack>
        <Title order={3} id={titleId}>
          {title}
        </Title>
        {children}
      </Stack>
    </Card>
  );
}

function LimitsForm({ limits }: { limits: RunLimits }) {
  const { t } = useTranslation();
  const update = useUpdateRunLimits();
  const operations = useOperations();
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [saved, setSaved] = useState(false);
  const titles = new Map((operations.data ?? []).map((op) => [op.name, op.title]));
  const dirty = Object.values(draft).some((group: object) => Object.keys(group).length > 0);
  const incomplete = Object.values(draft).some(isIncomplete);
  const required = (value: number | string) => (typeof value === 'string' ? t('auth.required') : undefined);

  const generalValue = (key: General) => {
    const pending = draft.general[key];
    return pending === undefined ? limits[key].value : (pending ?? limits[key].default);
  };
  const operationValue = (op: OperationLimit) => {
    const pending = draft.operations[op.name];
    return pending === undefined ? op.value : (pending ?? op.default);
  };
  const change = (next: Partial<Draft>) => {
    setSaved(false);
    setDraft({ ...draft, ...next });
  };
  const resetGeneral = (key: General, field: string) =>
    draft.general[key] === null ? (
      <Text size="xs" c="dimmed">
        {t('runLimits.willReset')}
      </Text>
    ) : limits[key].overridden ? (
      <Button
        size="compact-xs"
        variant="subtle"
        onClick={(event) => {
          guardFocus(event.currentTarget, event.currentTarget.parentElement?.querySelector('input') ?? null);
          change({ general: { ...draft.general, [key]: null } });
        }}
        aria-label={t('runLimits.resetLabel', { field })}
      >
        {t('runLimits.reset')}
      </Button>
    ) : null;

  const save = () =>
    update.mutate(
      {
        ...draft.general,
        ...(Object.keys(draft.operations).length > 0 ? { operations: draft.operations } : {}),
        ...(Object.keys(draft.capacity).length > 0 ? { capacity: draft.capacity } : {}),
        ...(Object.keys(draft.explorer).length > 0 ? { explorer: draft.explorer } : {}),
      } as RunLimitsUpdate,
      {
        onSuccess: () => {
          setDraft(EMPTY);
          setSaved(true);
        },
      },
    );

  const timeoutLabel = t('runLimits.fields.timeout');
  const idleLabel = t('runLimits.fields.idle_timeout');
  const idleOperations = limits.operations
    .filter((op) => op.idle_timeout)
    .map((op) => titles.get(op.name) ?? op.name)
    .join(', ');
  const capacityValue = (key: CapacityKey) => {
    const pending = draft.capacity[key];
    return pending === undefined ? limits.capacity[key].value : (pending ?? limits.capacity[key].default);
  };
  const memoryMb = Number(capacityValue('job_memory_limit_mb'));
  const concurrency = Number(capacityValue('worker_concurrency'));

  return (
    <Stack>
      {update.isError && <ErrorAlert error={update.error} />}
      <SettingsCard title={t('runLimits.generalTitle')}>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Stack gap={2}>
            <NumberInput
              label={timeoutLabel}
              description={t('runLimits.help.timeout', {
                value: formatLimit(limits.timeout.default),
                env: 'UBW_JOB_TIMEOUT_SECONDS',
              })}
              suffix=" min"
              min={1}
              max={TIMEOUT_MAX_MIN}
              allowDecimal={false}
              allowNegative={false}
              value={toMinutes(generalValue('timeout'))}
              onChange={(next) => change({ general: { ...draft.general, timeout: toSeconds(next) } })}
              error={required(generalValue('timeout'))}
            />
            <Text size="xs" c="dimmed">
              {limitText(generalValue('timeout'))}
            </Text>
            {resetGeneral('timeout', timeoutLabel)}
          </Stack>
          <Stack gap={2}>
            <NumberInput
              label={idleLabel}
              description={t('runLimits.help.idle_timeout', {
                value: limits.idle_timeout.default
                  ? formatLimit(limits.idle_timeout.default)
                  : t('runLimits.off'),
                env: 'UBW_JOB_IDLE_TIMEOUT_SECONDS',
                operations: idleOperations,
              })}
              suffix=" min"
              min={0}
              max={IDLE_MAX_MIN}
              allowDecimal={false}
              allowNegative={false}
              value={toMinutes(generalValue('idle_timeout'))}
              onChange={(next) => change({ general: { ...draft.general, idle_timeout: toSeconds(next) } })}
              error={required(generalValue('idle_timeout'))}
            />
            <Text size="xs" c="dimmed">
              {generalValue('idle_timeout') === 0
                ? t('runLimits.off')
                : limitText(generalValue('idle_timeout'))}
            </Text>
            {resetGeneral('idle_timeout', idleLabel)}
          </Stack>
        </SimpleGrid>
      </SettingsCard>

      <SettingsCard title={t('runLimits.operationsTitle')}>
        <Text size="sm" c="dimmed">
          {t('runLimits.operationsIntro')}
        </Text>
        <Table.ScrollContainer minWidth={640}>
          <Table striped withTableBorder aria-label={t('runLimits.operationsTitle')}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('runLimits.operation')}</Table.Th>
                <Table.Th style={{ whiteSpace: 'nowrap' }}>{t('runLimits.default')}</Table.Th>
                <Table.Th style={{ whiteSpace: 'nowrap' }}>{t('runLimits.limit')}</Table.Th>
                <Table.Th>
                  <VisuallyHidden>{t('runLimits.actions')}</VisuallyHidden>
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {limits.operations.map((op) => {
                const title = titles.get(op.name) ?? op.name;
                const pending = draft.operations[op.name];
                return (
                  <Table.Tr key={op.name}>
                    <Table.Td>
                      <Text size="sm">{title}</Text>
                      {op.idle_timeout && (
                        <Badge size="xs" variant="light" tt="none">
                          {t('runLimits.idleBadge')}
                        </Badge>
                      )}
                    </Table.Td>
                    <Table.Td style={{ whiteSpace: 'nowrap' }}>
                      <Text size="sm">{formatLimit(op.default)}</Text>
                      <Text size="xs" c="dimmed">
                        {t(`runLimits.sources.${op.default_source}`)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <NumberInput
                        aria-label={t('runLimits.limitOf', { operation: title })}
                        suffix=" min"
                        min={1}
                        max={TIMEOUT_MAX_MIN}
                        allowDecimal={false}
                        allowNegative={false}
                        w={140}
                        value={toMinutes(operationValue(op))}
                        onChange={(next) =>
                          change({ operations: { ...draft.operations, [op.name]: toSeconds(next) } })
                        }
                        error={required(operationValue(op))}
                      />
                      <Text size="xs" c="dimmed">
                        {limitText(operationValue(op))}
                      </Text>
                    </Table.Td>
                    <Table.Td style={{ whiteSpace: 'nowrap' }}>
                      {pending === null ? (
                        <Text size="xs" c="dimmed">
                          {t('runLimits.willReset')}
                        </Text>
                      ) : op.overridden ? (
                        <Button
                          size="compact-xs"
                          variant="subtle"
                          onClick={(event) => {
                            guardFocus(
                              event.currentTarget,
                              event.currentTarget.closest('tr')?.querySelector('input') ?? null,
                            );
                            change({ operations: { ...draft.operations, [op.name]: null } });
                          }}
                          aria-label={t('runLimits.resetLabel', { field: title })}
                        >
                          {t('runLimits.reset')}
                        </Button>
                      ) : null}
                    </Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </SettingsCard>

      <SettingsCard title={t('runLimits.capacityTitle')}>
        <Text size="sm" c="dimmed">
          {t('runLimits.capacityIntro')}
        </Text>
        {!limits.memory_supported && <Alert color="yellow">{t('runLimits.memoryUnsupported')}</Alert>}
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {CAPACITY.map((spec) => (
            <SettingNumberField
              key={spec.key}
              label={t(`runLimits.fields.${spec.key}`)}
              help={t(`runLimits.help.${spec.key}`)}
              setting={limits.capacity[spec.key]}
              pending={draft.capacity[spec.key]}
              onChange={(next) => change({ capacity: { ...draft.capacity, [spec.key]: next } })}
              env={spec.env}
              min={spec.min}
              max={spec.max}
              suffix={spec.suffix}
            />
          ))}
        </SimpleGrid>
        {memoryMb > 0 && concurrency > 0 && (
          <Text size="sm" c="dimmed">
            {t('runLimits.memoryTotal', {
              concurrency,
              total: memoryMb * concurrency,
            })}
          </Text>
        )}
      </SettingsCard>

      <SettingsCard title={t('runLimits.explorerTitle')}>
        <Text size="sm" c="dimmed">
          {t('runLimits.explorerIntro')}
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {EXPLORER.map((spec) => (
            <SettingNumberField
              key={spec.key}
              label={t(`runLimits.fields.${spec.key}`)}
              help={t(`runLimits.help.${spec.key}`)}
              setting={limits.explorer[spec.key]}
              pending={draft.explorer[spec.key]}
              onChange={(next) => change({ explorer: { ...draft.explorer, [spec.key]: next } })}
              env={spec.env}
              min={spec.min}
              max={spec.max}
              suffix={spec.suffix}
            />
          ))}
        </SimpleGrid>
      </SettingsCard>

      <Group justify="flex-end">
        {saved && (
          <Text size="sm" c="dimmed" role="status">
            {t('runLimits.saved')}
          </Text>
        )}
        <Button variant="default" disabled={!dirty} onClick={() => setDraft(EMPTY)}>
          {t('common.cancel')}
        </Button>
        <Button disabled={!dirty || incomplete} loading={update.isPending} onClick={save}>
          {t('common.save')}
        </Button>
      </Group>
    </Stack>
  );
}

/** Administración › Límites de las ejecuciones (permiso `runs.admin`): tiempo (ADR-017), capacidad y explorador
 * (ADR-018). */
export function RunLimitsPage() {
  const { t } = useTranslation();
  const limits = useRunLimits();
  return (
    <Stack maw={1100}>
      <PageTitle>{t('runLimits.title')}</PageTitle>
      <Text size="sm" c="dimmed">
        {t('runLimits.intro')}
      </Text>
      {limits.isPending && (
        <Center>
          <Loading />
        </Center>
      )}
      {limits.isError && <ErrorAlert error={limits.error} />}
      {limits.data && <LimitsForm limits={limits.data} />}
    </Stack>
  );
}
