import { Alert, Anchor, Badge, Loader, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { isApiError } from '../../../api/client';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { isActive, type RunDetail } from '../useRuns';
import { PendingConstraints } from './PendingConstraints';
import { type DumpResult, useDumpResult } from './useDump';
import { NO_CLIP_BADGE } from '../results/badges';
import { DownloadButton } from '../results/DownloadBar';
import { isDumpReport } from '../results/promotedArtifacts';
import { ResultSection } from '../results/ResultSection';
import { ResultTables } from './DumpTables';
import { namesList } from './dumpIssues';
import { operationTopic } from '../../../help/helpMap';

const STATUS_COLORS: Record<string, string> = {
  success: 'green',
  missing_target: 'gray',
  skipped: 'gray',
  error: 'red',
  enabled: 'green',
  failed: 'red',
  unverified: 'yellow',
};

const statusColor = (status: string): string => STATUS_COLORS[status] ?? 'gray';

function Constraints({ result }: { result: DumpResult }) {
  const { t } = useTranslation();
  const problems = (result.constraints ?? []).filter((c) => c.status !== 'enabled');
  if (problems.length === 0) return null;
  return (
    <Alert
      color={problems.some((c) => c.status === 'failed') ? 'red' : 'yellow'}
      title={t('dump.result.constraints')}
    >
      <Table withTableBorder aria-label={t('dump.result.constraints')}>
        <Table.Tbody>
          {problems.map((c) => (
            <Table.Tr key={`${c.table}.${c.constraint}`}>
              <Table.Td>
                {c.table}.{c.constraint}
              </Table.Td>
              <Table.Td style={{ whiteSpace: 'nowrap' }}>
                {/* Nunca se recorta (ADR-016, regla 6): con errores largos en la columna siguiente se cortaba. */}
                <Badge color={statusColor(c.status)} variant="light" {...NO_CLIP_BADGE}>
                  {t(`dump.result.constraintStatus.${c.status}`)}
                </Badge>
              </Table.Td>
              <Table.Td>{c.error}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Alert>
  );
}

/** Resultado de un volcado (`dump_apply`): filas por tabla, rechazos y constraints (Fase 8). */
export function DumpResultView({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const finished = !isActive(run.status) && run.status !== 'purged';
  const result = useDumpResult(run.id, finished);
  const previewId = String(run.params['preview_run']);
  const rejects = run.artifacts.find((a) => a.kind === 'rejects');
  // Informe Excel de util_bbdd: descarga principal de la sección; sale de Artefactos (ADR-016).
  const report = run.artifacts.find(isDumpReport);
  const mismatched = (result.data?.tables ?? []).filter((x) => x.row_difference).map((x) => x.table);

  return (
    <ResultSection
      id="run-dump-result"
      help={operationTopic('dump_apply')}
      title={t('dump.result.title')}
      actions={
        <>
          <Anchor component={Link} to={`/runs/${previewId}`} size="sm">
            {t('dump.result.preview')}
          </Anchor>
          {report && (
            <DownloadButton
              runId={run.id}
              artifact={report}
              label={t('dump.result.downloadReport')}
              primary
            />
          )}
        </>
      }
    >
      {!finished && (
        <Text size="sm" c="dimmed">
          {t('dump.result.pending')}
        </Text>
      )}
      <PendingConstraints run={run} />
      {result.isPending && finished && <Loader size="sm" aria-label={t('common.loading')} />}
      {result.isError && !isApiError(result.error, 404) && <ErrorAlert error={result.error} />}
      {result.data && (
        <>
          {result.data.cancelled && (
            <Alert color="orange" title={t('dump.result.cancelledTitle')}>
              <Text size="sm">
                {t('dump.result.cancelled', { count: (result.data.completed_tables ?? []).length })}
              </Text>
              {(result.data.completed_tables ?? []).length > 0 && (
                <Text size="sm">
                  {namesList(result.data.completed_tables ?? [], (count) => t('results.andMore', { count }))}
                </Text>
              )}
            </Alert>
          )}
          <Constraints result={result.data} />
          {result.data.consistent_read && (
            <Alert color="blue" title={t('dump.result.consistentTitle')}>
              {t(`dump.result.consistent.${result.data.consistent_read}`)}
            </Alert>
          )}
          {rejects && (
            <Alert color="yellow" title={t('dump.result.rejectsTitle')}>
              {t('dump.result.rejects')}
            </Alert>
          )}
          {mismatched.length > 0 && (
            <Alert color="orange" title={t('dump.result.mismatchTitle')}>
              {t('dump.result.mismatch', {
                tables: namesList(mismatched, (count) => t('results.andMore', { count })),
              })}
            </Alert>
          )}
          {result.data.tables.length > 0 && (
            <ResultTables
              result={result.data}
              runId={run.id}
              statusBadge={(table) => (
                <Badge color={statusColor(table.status)} variant="light" {...NO_CLIP_BADGE}>
                  {t(`dump.result.status.${table.status}`)}
                </Badge>
              )}
            />
          )}
          {!result.data.report && !result.data.cancelled && (
            <Text size="sm" c="dimmed">
              {t('dump.result.noReport')}
            </Text>
          )}
        </>
      )}
    </ResultSection>
  );
}
