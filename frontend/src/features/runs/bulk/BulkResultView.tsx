import { Alert, Anchor, SimpleGrid, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { isApiError } from '../../../api/client';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { ScrollTable } from '../../../components/ScrollTable';
import { type BulkResult, useBulkResult } from '../../bulk/useBulk';
import { isActive, type RunDetail } from '../useRuns';
import { ResultSection } from '../results/ResultSection';
import { Stat } from '../results/StatTiles';
import { operationTopic } from '../../../help/helpMap';

/**
 * Filas que la carga cambió en el destino. `committed` de util_bbdd cuenta las enviadas, también las apartadas (G37):
 * en un insert o un borrado manda el recuento de la tabla; en una actualización, las enviadas menos las apartadas.
 * Sin recuentos (`verify_counts` desactivado, 3.1.0) o sin el posterior (`target_rows_after` null), las enviadas menos
 * las apartadas; en un borrado, como mucho `matches` (filas del destino con esas claves, contadas por PK justo antes
 * de borrar): las claves que no existían no borran nada.
 */
function appliedRows(data: BulkResult): number {
  if (data.target_rows_before === null || data.target_rows_after === null) {
    const sent = (data.committed ?? 0) - (data.rejected ?? 0);
    const matches = data.matches;
    return data.operation === 'delete' && matches !== null && matches !== undefined
      ? Math.min(sent, matches)
      : sent;
  }
  if (data.operation === 'insert') return data.target_rows_after - data.target_rows_before;
  if (data.operation === 'delete') return data.target_rows_before - data.target_rows_after;
  return (data.committed ?? 0) - (data.rejected ?? 0);
}

/**
 * Resultado de una carga bulk (`bulk_apply`): filas aplicadas en el destino, recuento antes y después, rechazos (con
 * aviso si se apartaron todas) y particiones (Fase 9).
 */
export function BulkResultView({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const finished = !isActive(run.status) && run.status !== 'purged';
  const result = useBulkResult(run.id, finished);
  const previewId = String(run.params['preview_run']);
  const data = result.data;
  const allRejected = Boolean(data && data.rows > 0 && (data.rejected ?? 0) === data.rows);
  // Resultados anteriores a la 3.1.0 no traen `verify_counts`: se contaba siempre.
  const counted = data?.verify_counts !== false;
  const notCounted = t('bulk.preview.targetRowsNotCounted');

  return (
    <ResultSection
      id="run-bulk-result"
      help={operationTopic('bulk_apply')}
      title={t('bulk.result.title')}
      actions={
        <Anchor component={Link} to={`/runs/${previewId}`} size="sm">
          {t('bulk.result.preview')}
        </Anchor>
      }
    >
      {!finished && (
        <Text size="sm" c="dimmed">
          {t('bulk.result.pending')}
        </Text>
      )}
      {result.isPending && finished && <Loading size="sm" />}
      {result.isError && !isApiError(result.error, 404) && <ErrorAlert error={result.error} />}
      {data && (
        <>
          <SimpleGrid cols={{ base: 2, sm: 5 }}>
            <Stat label={t('bulk.result.rows')} value={data.rows} />
            <Stat label={t(`bulk.result.applied.${data.operation}`)} value={appliedRows(data)} />
            <Stat
              label={t('bulk.result.before')}
              value={data.target_rows_before ?? (counted ? '—' : notCounted)}
            />
            <Stat
              label={t('bulk.result.after')}
              value={data.target_rows_after ?? (counted ? '—' : notCounted)}
            />
            <Stat label={t('bulk.result.rejected')} value={data.rejected ?? 0} />
          </SimpleGrid>
          <Text size="xs" c="dimmed">
            {t('bulk.result.committedHelp')}
          </Text>
          {data.verified === false && data.target_rows_before !== null && data.target_rows_after !== null && (
            <Alert color="orange" title={t('bulk.result.mismatchTitle')}>
              {t(`bulk.result.mismatch.${data.operation}`, {
                committed: data.committed ?? 0,
                matches: data.matches ?? 0,
                delta: Math.abs(data.target_rows_after - data.target_rows_before),
              })}
            </Alert>
          )}
          {!counted && (
            <Alert color="blue" title={t('bulk.result.notCountedTitle')}>
              {t('bulk.result.notCounted')}
            </Alert>
          )}
          {counted && data.target_rows_after === null && (
            <Alert color="yellow" title={t('bulk.result.uncountedTitle')}>
              {t('bulk.result.uncounted')}
            </Alert>
          )}
          {data.cancelled && (
            <Alert color="orange" title={t('bulk.result.cancelledTitle')}>
              {data.committed
                ? t('bulk.result.cancelledPartial', { count: data.committed })
                : t('bulk.result.cancelledUndone')}
            </Alert>
          )}
          {data.error && (
            <Alert color="red" title={t('bulk.result.errorTitle')}>
              {data.error}
            </Alert>
          )}
          {allRejected && (
            <Alert color="orange" title={t('bulk.result.allRejectedTitle')}>
              {t('bulk.result.allRejected', { count: data.rows })}
            </Alert>
          )}
          {(data.rejected ?? 0) > 0 && !allRejected && (
            <Alert color="yellow" title={t('bulk.result.rejectsTitle')}>
              {t('bulk.result.rejects')}
            </Alert>
          )}
          {(data.pk_sync ?? []).length > 0 && (
            <ScrollTable striped withTableBorder label={t('bulk.result.pkSync')}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('bulk.result.pkSyncColumn')}</Table.Th>
                  <Table.Th>{t('bulk.result.pkSyncMax')}</Table.Th>
                  <Table.Th>{t('bulk.result.pkSyncState')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {(data.pk_sync ?? []).map((s) => (
                  <Table.Tr key={s.column}>
                    <Table.Td>{s.column}</Table.Td>
                    <Table.Td>{s.max_value ?? '—'}</Table.Td>
                    <Table.Td>
                      <Text size="sm" {...(s.status === 'error' ? { c: 'red' } : {})}>
                        {t(`bulk.result.pkSyncStatus.${s.status}`)}
                        {s.error ? `: ${s.error}` : ''}
                      </Text>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </ScrollTable>
          )}
          {(data.index_results ?? []).some((i) => i.action === 'failed') && (
            <Alert color="red" title={t('bulk.result.indexesFailedTitle')}>
              {t('bulk.result.indexesFailed')}
            </Alert>
          )}
          {(data.index_results ?? []).length > 0 && (
            <ScrollTable striped withTableBorder label={t('bulk.result.indexes')}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('bulk.result.indexesName')}</Table.Th>
                  <Table.Th>{t('bulk.result.indexesState')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {(data.index_results ?? []).map((i) => (
                  <Table.Tr key={i.index}>
                    <Table.Td>{i.index}</Table.Td>
                    <Table.Td>
                      <Text size="sm" {...(i.action === 'failed' ? { c: 'red' } : {})}>
                        {t(`bulk.result.indexesAction.${i.action}`)}
                        {i.error ? `: ${i.error}` : ''}
                      </Text>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </ScrollTable>
          )}
          {(data.partitions ?? []).length > 0 && (
            <ScrollTable striped withTableBorder label={t('bulk.result.partitions')}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>#</Table.Th>
                  <Table.Th>{t('bulk.result.rows')}</Table.Th>
                  <Table.Th>{t('bulk.result.error')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {(data.partitions ?? []).map((p) => (
                  <Table.Tr key={p.index}>
                    <Table.Td>{p.index + 1}</Table.Td>
                    <Table.Td>{p.rows}</Table.Td>
                    <Table.Td>{p.error ?? '—'}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </ScrollTable>
          )}
        </>
      )}
    </ResultSection>
  );
}
