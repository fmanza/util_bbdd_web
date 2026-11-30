import {
  Badge,
  Button,
  Card,
  Center,
  Group,
  Loader,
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

import { ErrorAlert } from '../../components/ErrorAlert';
import { formatLimit } from '../../components/format';
import { useOperations } from '../runs/useRuns';
import { type OperationLimit, type RunLimits, useRunLimits, useUpdateRunLimits } from './useRunLimits';

/** Rangos en minutos (los mismos que valida la API en segundos): de 1 min a 7 días; inactividad hasta 24 h. */
const TIMEOUT_MAX_MIN = 7 * 24 * 60;
const IDLE_MAX_MIN = 24 * 60;

type General = 'timeout' | 'idle_timeout';
/** Cambios pendientes en segundos: un valor nuevo o `null` (volver al valor por defecto). */
interface Draft {
  timeout?: number | null;
  idle_timeout?: number | null;
  operations: Record<string, number | null>;
}

const toMinutes = (seconds: number) => Math.max(0, Math.round(seconds / 60));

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
  const [draft, setDraft] = useState<Draft>({ operations: {} });
  const [saved, setSaved] = useState(false);
  const titles = new Map((operations.data ?? []).map((op) => [op.name, op.title]));
  const dirty =
    draft.timeout !== undefined ||
    draft.idle_timeout !== undefined ||
    Object.keys(draft.operations).length > 0;

  const generalValue = (key: General) => {
    const pending = draft[key];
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
    draft[key] === null ? (
      <Text size="xs" c="dimmed">
        {t('runLimits.willReset')}
      </Text>
    ) : limits[key].overridden ? (
      <Button
        size="compact-xs"
        variant="subtle"
        onClick={() => change({ [key]: null })}
        aria-label={t('runLimits.resetLabel', { field })}
      >
        {t('runLimits.reset')}
      </Button>
    ) : null;

  const save = () =>
    update.mutate(
      {
        ...(draft.timeout !== undefined ? { timeout: draft.timeout } : {}),
        ...(draft.idle_timeout !== undefined ? { idle_timeout: draft.idle_timeout } : {}),
        ...(Object.keys(draft.operations).length > 0 ? { operations: draft.operations } : {}),
      },
      {
        onSuccess: () => {
          setDraft({ operations: {} });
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
              onChange={(next) => typeof next === 'number' && change({ timeout: next * 60 })}
            />
            <Text size="xs" c="dimmed">
              {formatLimit(generalValue('timeout'))}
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
              onChange={(next) => typeof next === 'number' && change({ idle_timeout: next * 60 })}
            />
            <Text size="xs" c="dimmed">
              {generalValue('idle_timeout') ? formatLimit(generalValue('idle_timeout')) : t('runLimits.off')}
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
                          typeof next === 'number' &&
                          change({ operations: { ...draft.operations, [op.name]: next * 60 } })
                        }
                      />
                      <Text size="xs" c="dimmed">
                        {formatLimit(operationValue(op))}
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
                          onClick={() => change({ operations: { ...draft.operations, [op.name]: null } })}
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

      <Group justify="flex-end">
        {saved && (
          <Text size="sm" c="dimmed" role="status">
            {t('runLimits.saved')}
          </Text>
        )}
        <Button variant="default" disabled={!dirty} onClick={() => setDraft({ operations: {} })}>
          {t('common.cancel')}
        </Button>
        <Button disabled={!dirty} loading={update.isPending} onClick={save}>
          {t('common.save')}
        </Button>
      </Group>
    </Stack>
  );
}

/** Administración › Límites de las ejecuciones (permiso `runs.admin`, ADR-017). */
export function RunLimitsPage() {
  const { t } = useTranslation();
  const limits = useRunLimits();
  return (
    <Stack maw={1100}>
      <Title order={2}>{t('runLimits.title')}</Title>
      <Text size="sm" c="dimmed">
        {t('runLimits.intro')}
      </Text>
      {limits.isPending && (
        <Center>
          <Loader aria-label={t('common.loading')} />
        </Center>
      )}
      {limits.isError && <ErrorAlert error={limits.error} />}
      {limits.data && <LimitsForm limits={limits.data} />}
    </Stack>
  );
}
