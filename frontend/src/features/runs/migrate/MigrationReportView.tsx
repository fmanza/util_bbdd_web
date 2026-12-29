import { Alert, Anchor, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { isApiError } from '../../../api/client';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { isActive, type RunDetail } from '../useRuns';
import { FkMismatches } from './PlanViewer';
import { Conflicts, RejectedObjects, ViewChecks } from './ReportLists';
import {
  Failures,
  LongKeys,
  MissingReferences,
  SkippedKeys,
  TextSettings,
  UndoObjects,
} from './ReportChecks';
import { UndoLauncher } from './UndoView';
import { useMigrationReport } from './useMigrate';
import { ExcelBook, ExcelMissing } from '../results/ExcelBook';
import { ResultSection } from '../results/ResultSection';
import { operationTopic } from '../../../help/helpMap';

/** Resultado de una ejecución `migrate_apply`: conflictos, FK, vistas y sentencias aplicadas (Fase 7). */
export function MigrationReportView({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const finished = !isActive(run.status) && run.status !== 'purged';
  const report = useMigrationReport(run.id, finished);
  const mode = String(run.params['mode']);
  const planId = String(run.params['plan_run']);
  // Sin informe (murió antes de escribirlo) también se ofrece borrar: la API mira qué llegó a crear.
  const noReport = report.isError && isApiError(report.error, 404);
  const canUndo =
    mode === 'apply' &&
    (run.status === 'failed' || run.status === 'cancelled') &&
    (noReport || (report.data !== undefined && report.data.applied > 0 && !report.data.undo?.complete));

  return (
    <ResultSection
      id="run-migration-report"
      help={operationTopic('migrate_apply')}
      title={t(`migrate.report.title.${mode}`)}
      actions={
        <>
          <Anchor component={Link} to={`/runs/${planId}`} size="sm">
            {t('migrate.report.plan')}
          </Anchor>
          <ExcelBook run={run} content={mode === 'dry_run' ? 'check' : 'result'} primary />
        </>
      }
    >
      <Text size="sm">
        {t('migrate.report.target', {
          target: report.data?.confirm_text ?? String(run.params['target_connection']),
        })}
      </Text>
      {!finished && (
        <Text size="sm" c="dimmed">
          {t('migrate.report.pending')}
        </Text>
      )}
      {report.isPending && finished && <Loading size="sm" />}
      {report.isError && !noReport && <ErrorAlert error={report.error} />}
      {report.data && (
        <Stack>
          <ExcelMissing excel={report.data.excel} />
          {report.data.conflicts && report.data.conflicts.length > 0 && (
            <Alert color="red" title={t('migrate.report.conflictsTitle')}>
              <Text size="sm">{t('migrate.report.conflicts')}</Text>
              <Conflicts names={report.data.conflicts} runId={run.id} />
            </Alert>
          )}
          {report.data.text && <TextSettings text={report.data.text} />}
          {mode === 'dry_run' && <MissingReferences items={report.data.missing_references} runId={run.id} />}
          <LongKeys items={report.data.long_keys} runId={run.id} />
          <FkMismatches items={report.data.fk_mismatches ?? []} blocking={report.data.fk_blocking ?? false} />
          <RejectedObjects items={report.data.objects ?? []} runId={run.id} />
          <ViewChecks items={report.data.views ?? []} runId={run.id} />
          {report.data.mode === 'apply' && (
            <Text size="sm">
              {t('migrate.report.applied', { applied: report.data.applied, total: report.data.statements })}
            </Text>
          )}
          {report.data.cancelled && (
            <Alert color="orange" title={t('migrate.report.cancelledTitle')}>
              {t('migrate.report.cancelled', {
                applied: report.data.applied,
                total: report.data.statements,
              })}
            </Alert>
          )}
          {report.data.failures.length === 0 && report.data.error && (
            <Alert
              color="red"
              title={t('migrate.report.failedTitle', { n: report.data.failed_position ?? '?' })}
            >
              <Stack gap={4}>
                {report.data.failed_statement && (
                  <Text size="sm" ff="monospace">
                    {report.data.failed_statement}
                  </Text>
                )}
                <Text size="sm">{report.data.error}</Text>
                <Text size="sm">{t('migrate.report.partial')}</Text>
              </Stack>
            </Alert>
          )}
          <Failures items={report.data.failures} runId={run.id} />
          <SkippedKeys items={report.data.skipped} runId={run.id} />
          {report.data.undo && (
            <Alert
              color={report.data.undo.complete ? 'green' : 'orange'}
              title={t(`migrate.report.undo.${report.data.undo.complete ? 'complete' : 'partial'}`)}
            >
              <UndoObjects report={report.data.undo} runId={run.id} />
            </Alert>
          )}
          {report.data.partial && (
            <Alert color="yellow" title={t('migrate.report.dryPartialTitle')}>
              {t('migrate.report.dryPartial')}
            </Alert>
          )}
          {mode === 'dry_run' && run.status === 'succeeded' && (
            <Alert color="green" title={t('migrate.report.dryOkTitle')}>
              {t('migrate.report.dryOk')}
            </Alert>
          )}
        </Stack>
      )}
      {canUndo && <UndoLauncher run={run} />}
    </ResultSection>
  );
}
