import { Alert, Anchor, Badge, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { isApiError } from '../../../api/client';
import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { type Column, SHORT_LIST } from '../../../components/tableState';
import { isActive, type RunDetail } from '../useRuns';
import { PendingConstraints } from './PendingConstraints';
import { type DumpResult, useDumpResult } from './useDump';
import { NO_CLIP_BADGE } from '../results/badges';
import { DownloadButton } from '../results/DownloadBar';
import { ExpandableNames } from '../results/ExpandableNames';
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

type Constraint = NonNullable<DumpResult['constraints']>[number];
const constraintName = (c: Constraint) => `${c.table}.${c.constraint}`;

function ConstraintStatus({ status }: { status: string }) {
  const { t } = useTranslation();
  // Nunca se recorta (ADR-016, regla 6): con errores largos en la columna siguiente se cortaba.
  return (
    <Badge color={statusColor(status)} variant="light" {...NO_CLIP_BADGE}>
      {t(`dump.result.constraintStatus.${status}`)}
    </Badge>
  );
}

function Constraints({ result }: { result: DumpResult }) {
  const { t } = useTranslation();
  const problems = (result.constraints ?? []).filter((c) => c.status !== 'enabled');
  if (problems.length === 0) return null;
  const columns: Column<Constraint>[] = [
    {
      key: 'name',
      header: t('dump.result.constraint'),
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: constraintName,
      cell: constraintName,
    },
    {
      key: 'status',
      header: t('runs.statusLabel'),
      nowrap: true,
      sortable: true,
      value: (c) => t(`dump.result.constraintStatus.${c.status}`),
      cell: (c) => <ConstraintStatus status={c.status} />,
    },
    {
      key: 'error',
      header: t('dump.result.error'),
      searchable: true,
      value: (c) => c.error,
      cell: (c) => c.error,
    },
  ];
  return (
    <Alert
      color={problems.some((c) => c.status === 'failed') ? 'red' : 'yellow'}
      title={t('dump.result.constraints')}
    >
      {problems.length > SHORT_LIST ? (
        <DataTable
          mode="client"
          rows={problems}
          rowKey={constraintName}
          columns={columns}
          label={t('dump.result.constraints')}
          searchLabel={t('dump.result.searchConstraint')}
          empty={t('table.noMatches')}
        />
      ) : (
        <Table withTableBorder aria-label={t('dump.result.constraints')}>
          <Table.Tbody>
            {problems.map((c) => (
              <Table.Tr key={constraintName(c)}>
                <Table.Td>{constraintName(c)}</Table.Td>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  <ConstraintStatus status={c.status} />
                </Table.Td>
                <Table.Td>{c.error}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </Alert>
  );
}

type IndexResult = NonNullable<DumpResult['index_results']>[number];
const indexName = (i: IndexResult) => `${i.table}.${i.index}`;

/** Índices del destino que no se pudieron reconstruir; los datos sí están cargados. */
function LostIndexes({ result }: { result: DumpResult }) {
  const { t } = useTranslation();
  const lost = (result.index_results ?? []).filter((i) => i.action === 'failed');
  if (lost.length === 0) return null;
  const columns: Column<IndexResult>[] = [
    {
      key: 'name',
      header: t('dump.result.index'),
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: indexName,
      cell: indexName,
    },
    {
      key: 'error',
      header: t('dump.result.error'),
      searchable: true,
      value: (i) => i.error,
      cell: (i) => i.error,
    },
  ];
  return (
    <Alert color="red" title={t('dump.result.indexesFailedTitle')}>
      <Text size="sm">{t('dump.result.indexesFailed')}</Text>
      <DataTable
        mode="client"
        rows={lost}
        rowKey={indexName}
        columns={columns}
        label={t('dump.result.indexesFailedTitle')}
        searchLabel={t('dump.result.searchIndex')}
        empty={t('table.noMatches')}
      />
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
      {result.isPending && finished && <Loading size="sm" />}
      {result.isError && !isApiError(result.error, 404) && <ErrorAlert error={result.error} />}
      {result.data && (
        <>
          {result.data.cancelled && (
            <Alert color="orange" title={t('dump.result.cancelledTitle')}>
              <Text size="sm">
                {t('dump.result.cancelled', { count: (result.data.completed_tables ?? []).length })}
              </Text>
              {/* Sin tabla de resultados debajo: la lista entera se abre aquí. */}
              <ExpandableNames
                names={result.data.completed_tables ?? []}
                label={t('dump.result.completedTables')}
                shown={SHORT_LIST}
              />
            </Alert>
          )}
          <Constraints result={result.data} />
          <LostIndexes result={result.data} />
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
