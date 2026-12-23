import { Alert, Anchor, Badge, List, Loader, Stack, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { isApiError } from '../../../api/client';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { isActive, type RunDetail } from '../useRuns';
import { FkMismatches } from './PlanViewer';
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
      {report.isPending && finished && <Loader size="sm" aria-label={t('common.loading')} />}
      {report.isError && !noReport && <ErrorAlert error={report.error} />}
      {report.data && (
        <Stack>
          <ExcelMissing excel={report.data.excel} />
          {report.data.conflicts && report.data.conflicts.length > 0 && (
            <Alert color="red" title={t('migrate.report.conflictsTitle')}>
              <Text size="sm">{t('migrate.report.conflicts')}</Text>
              <List size="sm">
                {report.data.conflicts.map((name) => (
                  <List.Item key={name}>{name}</List.Item>
                ))}
              </List>
            </Alert>
          )}
          {report.data.text && <TextSettings text={report.data.text} />}
          {mode === 'dry_run' && <MissingReferences items={report.data.missing_references} />}
          <LongKeys items={report.data.long_keys} />
          <FkMismatches items={report.data.fk_mismatches ?? []} blocking={report.data.fk_blocking ?? false} />
          {report.data.objects && report.data.objects.length > 0 && (
            <Table striped withTableBorder aria-label={t('migrate.report.objects')}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('migrate.report.objects')}</Table.Th>
                  <Table.Th>{t('migrate.report.detail')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {report.data.objects.map((o, index) => (
                  <Table.Tr key={index}>
                    <Table.Td>
                      <Text size="sm" ff="monospace">
                        {o.statement}
                      </Text>
                    </Table.Td>
                    <Table.Td>{o.error}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
          {report.data.views && report.data.views.length > 0 && (
            <Table striped withTableBorder aria-label={t('migrate.report.views')}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('migrate.report.view')}</Table.Th>
                  <Table.Th>{t('migrate.report.validation')}</Table.Th>
                  <Table.Th>{t('migrate.report.detail')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {report.data.views.map((v) => (
                  <Table.Tr key={v.view}>
                    <Table.Td>{v.view}</Table.Td>
                    <Table.Td>
                      <Badge color={v.valid === false ? 'red' : v.valid ? 'green' : 'gray'} variant="light">
                        {t(`migrate.report.valid.${String(v.valid)}`)}
                      </Badge>
                    </Table.Td>
                    <Table.Td>{v.error ?? v.method}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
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
          <Failures items={report.data.failures} />
          <SkippedKeys items={report.data.skipped} />
          {report.data.undo && (
            <Alert
              color={report.data.undo.complete ? 'green' : 'orange'}
              title={t(`migrate.report.undo.${report.data.undo.complete ? 'complete' : 'partial'}`)}
            >
              <UndoObjects report={report.data.undo} />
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
