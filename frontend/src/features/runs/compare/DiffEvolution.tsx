import { Alert, Badge, NativeSelect, Stack, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { formatDateTime } from '../../../components/format';
import type { Column } from '../../../components/tableState';
import { NO_CLIP_BADGE } from '../results/badges';
import type { CsvCell } from '../results/csv';
import { CsvButtons } from '../results/CsvButtons';
import { StatTiles } from '../results/StatTiles';
import { type DiffEvolution, type DiffItem, useBaselineCandidates, useDiffEvolution } from './useDiff';

type Change = 'new' | 'resolved' | 'persisting';
interface ChangeRow {
  change: Change;
  item: DiffItem;
}
const CHANGES: readonly { change: Change; color: string }[] = [
  { change: 'new', color: 'red' },
  { change: 'resolved', color: 'green' },
  { change: 'persisting', color: 'gray' },
];

/** Diferencias nuevas, resueltas y que siguen en una sola tabla: los contadores filtran (ADR-016, regla 2). */
function EvolutionTable({ evolution, runId }: { evolution: DiffEvolution; runId: string }) {
  const { t } = useTranslation();
  const [filter, setFilter] = useState<Change | null>(null);
  const all = CHANGES.flatMap(({ change }) => evolution[change].map((item): ChangeRow => ({ change, item })));
  const rows = filter ? all.filter((row) => row.change === filter) : all;
  const objectName = ({ item }: ChangeRow) =>
    `${item.table ? `${item.table}.${item.name}` : item.name}${
      item.attribute && item.kind === 'column' ? ` (${t(`diff.attributes.${item.attribute}`)})` : ''
    }`;
  const text = (key: string, header: string, value: (row: ChangeRow) => string | null | undefined) => ({
    key,
    header,
    sortable: true,
    searchable: true,
    value,
    cell: value,
  });
  const columns: Column<ChangeRow>[] = [
    {
      key: 'change',
      header: t('diff.evolution.change'),
      nowrap: true,
      sortable: true,
      value: (row) => t(`diff.evolution.${row.change}`),
      cell: (row) => (
        <Badge
          color={CHANGES.find((x) => x.change === row.change)?.color ?? 'gray'}
          variant="light"
          {...NO_CLIP_BADGE}
        >
          {t(`diff.evolution.${row.change}`)}
        </Badge>
      ),
    },
    text('kind', t('diff.evolution.kind'), (row) => t(`diff.kinds.${row.item.kind}`)),
    { ...text('object', t('diff.evolution.object'), objectName), rowHeader: true },
    text('status', t('diff.state'), (row) => t(`diff.status.${row.item.status}`)),
    text('source', t('diff.source'), (row) => row.item.source),
    text('target', t('diff.target'), (row) => row.item.target),
  ];
  const csvRow = (row: ChangeRow): CsvCell[] => columns.map((column) => column.value?.(row));
  return (
    <>
      <StatTiles
        cols={3}
        tiles={CHANGES.map(({ change, color }) => ({
          key: change,
          label: t(`diff.evolution.${change}`),
          value: evolution[change].length,
          color: evolution[change].length ? color : undefined,
          active: filter === change,
          onClick: () => setFilter(filter === change ? null : change),
        }))}
      />
      <DataTable
        mode="client"
        rows={rows}
        rowKey={({ change, item }) =>
          `${change}|${item.kind}|${item.table ?? ''}|${item.name}|${item.attribute ?? ''}`
        }
        columns={columns}
        label={t('diff.evolution.table')}
        searchLabel={t('diff.evolution.search')}
        empty={t(rows.length === 0 ? 'diff.evolution.none' : 'table.noMatches')}
        toolbar={
          all.length > 0 && (
            <CsvButtons
              headers={columns.map((column) => column.header)}
              filtered={rows.map(csvRow)}
              all={all.map(csvRow)}
              filename={`evolucion_comparacion_${runId}`}
            />
          )
        }
      />
    </>
  );
}

/** Mejora de la Fase 6: qué cambió respecto a otra comparación del proyecto. */
export function DiffEvolutionPanel({ runId, projectId }: { runId: string; projectId: number }) {
  const { t } = useTranslation();
  const candidates = useBaselineCandidates(projectId, runId, true);
  const [baseline, setBaseline] = useState<string | null>(null);
  const evolution = useDiffEvolution(runId, baseline);

  return (
    <Stack>
      <Title order={4}>{t('diff.evolution.title')}</Title>
      {candidates.isError && <ErrorAlert error={candidates.error} />}
      {candidates.data && candidates.data.length === 0 && (
        <Text size="sm" c="dimmed">
          {t('diff.evolution.noCandidates')}
        </Text>
      )}
      {candidates.data && candidates.data.length > 0 && (
        <NativeSelect
          label={t('diff.evolution.baseline')}
          value={baseline ?? ''}
          onChange={(event) => setBaseline(event.currentTarget.value || null)}
          data={[
            { value: '', label: t('diff.evolution.choose') },
            ...candidates.data.map((run) => ({
              value: run.id,
              label: `${formatDateTime(run.created_at)} · ${run.id.slice(-8)}${run.username ? ` · ${run.username}` : ''}`,
            })),
          ]}
        />
      )}
      {evolution.isPending && baseline !== null && <Loading size="sm" />}
      {evolution.isError && <ErrorAlert error={evolution.error} />}
      {evolution.data && (
        <Stack>
          {!evolution.data.labels_match && (
            <Alert color="yellow" title={t('diff.evolution.differentTitle')}>
              {t('diff.evolution.different')}
            </Alert>
          )}
          <EvolutionTable evolution={evolution.data} runId={runId} />
        </Stack>
      )}
    </Stack>
  );
}
