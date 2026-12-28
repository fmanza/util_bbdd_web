import {
  Alert,
  Anchor,
  Button,
  Card,
  Center,
  Code,
  Group,
  List,
  Progress,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import { PageTitle } from '../../components/PageTitle';
import { PageError } from '../../components/PageError';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { Modal } from '../../components/Modal';
import { guardFocus } from '../../components/focus';
import { formatBytes, formatDateTime, formatDuration } from '../../components/format';
import { SavePresetButton } from '../presets/SavePresetButton';
import { canRole } from '../projects/useProjects';
import { ArtifactBrowser } from './ArtifactBrowser';
import { BulkPreviewViewer } from './bulk/BulkPreviewViewer';
import { BulkResultView } from './bulk/BulkResultView';
import { DiffViewer } from './compare/DiffViewer';
import { DumpPreviewViewer } from './dump/DumpPreviewViewer';
import { DumpResultView } from './dump/DumpResultView';
import { MigrationReportView } from './migrate/MigrationReportView';
import { PlanViewer } from './migrate/PlanViewer';
import { UndoReportView } from './migrate/UndoView';
import { useScreenHelp } from '../../help/helpContext';
import { operationTopic } from '../../help/helpMap';
import { RunOutputs } from './RunOutputs';
import { RunStatusBadge } from './RunStatusBadge';
import { RunParamsSummary } from './RunParamsSummary';
import {
  archiveUrl,
  isActive,
  useCancelRun,
  useLiveRun,
  useOperations,
  usePurgeRun,
  useRelaunchRun,
} from './useRuns';

/** Operaciones que no se relanzan (la API responde 409): aplicar una migración exige un modo seco nuevo. */
const NOT_RELAUNCHABLE = new Set([
  'migrate_apply',
  'migrate_undo',
  'dump_apply',
  'bulk_apply',
  'dump_restore',
  // Sale de la pestaña Carga, no del formulario de lanzamiento: hay que repetirla allí.
  'bulk_preview',
]);
/**
 * Escrituras que en curso se confirman antes de cancelar: paran entre pasos (sentencias, lotes; ADR-008/009/010) o,
 * en la restauración de constraints, se cortan y dejan el resto sin reactivar.
 */
const CONFIRM_CANCEL: Record<string, 'migrate' | 'undo' | 'dump' | 'bulk' | 'restore'> = {
  migrate_apply: 'migrate',
  migrate_undo: 'undo',
  dump_apply: 'dump',
  bulk_apply: 'bulk',
  dump_restore: 'restore',
};
/** Textos del modal de confirmación de cada una. */
const CANCEL_TEXTS = {
  migrate: {
    title: 'runs.cancelApplyTitle',
    body: 'runs.cancelApplyBody',
    keep: 'runs.keepRunning',
    stop: 'runs.cancelApply',
  },
  undo: {
    title: 'runs.cancelUndoTitle',
    body: 'runs.cancelUndoBody',
    keep: 'runs.keepUndoing',
    stop: 'runs.cancelUndo',
  },
  dump: {
    title: 'runs.cancelDumpTitle',
    body: 'runs.cancelDumpBody',
    keep: 'runs.keepDumping',
    stop: 'runs.cancelDump',
  },
  bulk: {
    title: 'runs.cancelBulkTitle',
    body: 'runs.cancelBulkBody',
    keep: 'runs.keepLoading',
    stop: 'runs.cancelBulk',
  },
  restore: {
    title: 'runs.cancelRestoreTitle',
    body: 'runs.cancelRestoreBody',
    keep: 'runs.keepRestoring',
    stop: 'runs.cancelRestore',
  },
} as const;

/** Cada ejecución monta su propia vista: lo escrito para confirmar en una no pasa a la siguiente. */
export function RunDetailPage() {
  const runId = useParams().runId ?? '';
  return <RunDetailView key={runId} runId={runId} />;
}

function RunDetailView({ runId }: { runId: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: run, isPending, isError, error, polling } = useLiveRun(runId);
  const cancel = useCancelRun(runId);
  const relaunch = useRelaunchRun(runId);
  const purge = usePurgeRun(runId);
  const [confirmPurge, setConfirmPurge] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  // Catálogo (en caché 1 h): título legible y tarjetas de la configuración.
  const operations = useOperations();
  // La ayuda (F1, «?») de esta pantalla es la de la operación (H1).
  useScreenHelp(run ? operationTopic(run.operation) : null);

  if (isPending) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  if (isError) {
    return <PageError title={t('runs.unavailable')} error={error} />;
  }

  const editor = canRole(run.my_role, 'editor');
  const active = isActive(run.status);
  // Aplicar una migración, volcar, cargar datos o restaurar constraints: se confirma antes.
  const stepKind =
    run.status === 'running' && (!run.operation.startsWith('migrate_') || run.params['mode'] === 'apply')
      ? CONFIRM_CANCEL[run.operation]
      : undefined;
  const cancelTexts = CANCEL_TEXTS[stepKind ?? 'migrate'];
  const operation = operations.data?.find((op) => op.name === run.operation);
  // Los avisos de un formato de la documentación salen en su tarjeta; aquí, el resto (y todos en ejecuciones antiguas).
  const byFormat = new Set(Object.values(run.warnings_by_format ?? {}).flat());
  const generalWarnings = (run.warnings ?? []).filter((warning) => !byFormat.has(warning));
  // La documentación muestra el sitio HTML y el visor Markdown: a todo el ancho (1.15.0); el resto, hasta 1100 px.
  const wide = run.operation === 'documentation';

  return (
    <Stack maw={wide ? undefined : 1100}>
      <Group justify="space-between">
        <Stack gap={2}>
          <PageTitle>{t('runs.detailTitle', { operation: operation?.title ?? run.operation })}</PageTitle>
          <Text size="sm" c="dimmed">
            <Anchor component={Link} to={`/projects/${run.project_id}`} underline="always">
              {run.project_name}
            </Anchor>{' '}
            · <Code>{run.id}</Code>
          </Text>
        </Stack>
        <Group gap="xs">
          {editor && active && (
            <Button
              color="orange"
              variant="light"
              onClick={() => (stepKind ? setConfirmCancel(true) : cancel.mutate())}
              // Desaparece solo, al terminar la ejecución.
              onFocus={(event) => guardFocus(event.currentTarget)}
              loading={cancel.isPending}
              disabled={run.cancel_requested}
            >
              {run.cancel_requested ? t('runs.cancelling') : t('runs.cancel')}
            </Button>
          )}
          {editor && !active && run.status !== 'purged' && !NOT_RELAUNCHABLE.has(run.operation) && (
            <Button
              variant="light"
              loading={relaunch.isPending}
              onClick={() =>
                relaunch.mutate(undefined, { onSuccess: (next) => void navigate(`/runs/${next.id}`) })
              }
            >
              {t('runs.relaunch')}
            </Button>
          )}
          {editor && operation?.form && <SavePresetButton projectId={run.project_id} runId={run.id} />}
          {run.artifacts.length > 0 && (
            <Button component="a" href={archiveUrl(run.id)} variant="default">
              {t('runs.downloadZip')}
            </Button>
          )}
          {editor && !active && run.status !== 'purged' && (
            <Button color="red" variant="subtle" onClick={() => setConfirmPurge(true)}>
              {t('runs.purge')}
            </Button>
          )}
        </Group>
      </Group>
      {(cancel.isError || relaunch.isError || purge.isError) && (
        <ErrorAlert error={cancel.error ?? relaunch.error ?? purge.error} />
      )}

      <Card withBorder>
        <Stack gap="xs" aria-live="polite" aria-atomic="true">
          <Group>
            <RunStatusBadge status={run.status} />
            <Text size="sm">
              {run.progress_message ??
                t(`runs.phases.${run.phase ?? 'queued'}`, { defaultValue: run.phase ?? '' })}
            </Text>
          </Group>
          {(active || run.progress_pct !== null) && (
            <Progress
              value={run.progress_pct ?? 0}
              animated={run.status === 'running'}
              aria-label={t('runs.progressLabel', { pct: run.progress_pct ?? 0 })}
            />
          )}
          {run.error_message && (
            <Alert
              color={run.status === 'cancelled' ? 'orange' : 'red'}
              title={t(`runs.status.${run.status}`)}
            >
              {run.error_message}
            </Alert>
          )}
          {generalWarnings.length > 0 && (
            <Alert color="yellow" title={t('runs.warningsTitle')}>
              <List size="sm">
                {generalWarnings.map((warning) => (
                  <List.Item key={warning}>{warning}</List.Item>
                ))}
              </List>
            </Alert>
          )}
          {polling && active && (
            <Text size="xs" c="dimmed">
              {t('runs.polling')}
            </Text>
          )}
        </Stack>
      </Card>

      <Group component="dl" gap="xs" m={0} style={{ columnGap: 'var(--mantine-spacing-xl)' }}>
        {[
          { key: 'user', label: t('runs.user'), value: run.username ?? '—' },
          { key: 'createdAt', label: t('runs.createdAt'), value: formatDateTime(run.created_at) },
          { key: 'duration', label: t('runs.duration'), value: formatDuration(run.duration_seconds) },
          { key: 'size', label: t('runs.size'), value: formatBytes(run.size_bytes) },
        ].map((item) => (
          <div key={item.key}>
            <Text component="dt" size="xs" c="dimmed">
              {item.label}
            </Text>
            <Text component="dd" size="sm" m={0}>
              {item.value}
            </Text>
          </div>
        ))}
        {run.schedule_name && (
          <div>
            <Text component="dt" size="xs" c="dimmed">
              {t('runs.scheduledBy')}
            </Text>
            <Text component="dd" size="sm" m={0}>
              {run.schedule_name}
            </Text>
          </div>
        )}
        {run.relaunched_from && (
          <div>
            <Text component="dt" size="xs" c="dimmed">
              {t('runs.relaunchedFrom')}
            </Text>
            <Text component="dd" size="sm" m={0}>
              {run.relaunched_from_exists ? (
                <Anchor component={Link} to={`/runs/${run.relaunched_from}`}>
                  <Code>{run.relaunched_from}</Code>
                </Anchor>
              ) : (
                // Un administrador la eliminó (D7): el id, sin enlace a un 404.
                <>
                  <Code>{run.relaunched_from}</Code> {t('runs.relaunchedFromDeleted')}
                </>
              )}
            </Text>
          </div>
        )}
      </Group>

      <RunParamsSummary run={run} operation={operation} operationPending={operations.isPending} />

      {run.operation === 'migrate_plan' && run.status === 'succeeded' && <PlanViewer run={run} />}
      {run.operation === 'migrate_apply' && <MigrationReportView run={run} />}
      {run.operation === 'migrate_undo' && <UndoReportView run={run} />}
      {run.operation === 'dump_preview' && run.status === 'succeeded' && <DumpPreviewViewer run={run} />}
      {run.operation === 'dump_apply' && <DumpResultView run={run} />}
      {run.operation === 'bulk_preview' && run.status === 'succeeded' && <BulkPreviewViewer run={run} />}
      {run.operation === 'bulk_apply' && <BulkResultView run={run} />}
      {run.operation === 'compare' && run.status === 'succeeded' && (
        <DiffViewer runId={run.id} projectId={run.project_id} />
      )}
      {run.operation === 'documentation' && run.has_diff && (
        <DiffViewer runId={run.id} projectId={run.project_id} source="documentation" />
      )}
      {run.status !== 'purged' && <RunOutputs run={run} />}

      <Title order={3}>{t('runs.artifacts')}</Title>
      {run.status === 'purged' ? (
        <Text c="dimmed">{t('runs.purgedBody')}</Text>
      ) : (
        <ArtifactBrowser runId={run.id} operation={run.operation} artifacts={run.artifacts} />
      )}

      <Modal
        opened={confirmCancel && stepKind !== undefined}
        onClose={() => setConfirmCancel(false)}
        title={t(cancelTexts.title)}
      >
        <Stack>
          <Text>{t(cancelTexts.body)}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirmCancel(false)}>
              {t(cancelTexts.keep)}
            </Button>
            <Button
              color="orange"
              loading={cancel.isPending}
              onClick={() => cancel.mutate(undefined, { onSuccess: () => setConfirmCancel(false) })}
            >
              {t(cancelTexts.stop)}
            </Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={confirmPurge} onClose={() => setConfirmPurge(false)} title={t('runs.purgeTitle')}>
        <Stack>
          <Text>{t('runs.purgeBody', { id: run.id })}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirmPurge(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              loading={purge.isPending}
              onClick={() => purge.mutate(undefined, { onSuccess: () => setConfirmPurge(false) })}
            >
              {t('runs.purge')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
