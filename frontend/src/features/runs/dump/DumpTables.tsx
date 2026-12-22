import { Badge } from '@mantine/core';
import type { TFunction } from 'i18next';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import type { Column } from '../../../components/tableState';
import type { CsvCell } from '../results/csv';
import { NO_CLIP_BADGE } from '../results/badges';
import { CsvButtons } from '../results/CsvButtons';
import { StatTiles } from '../results/StatTiles';
import { ISSUES_FIRST_FROM, previewHasIssues } from './dumpIssues';
import type { DumpPreview, DumpPreviewTable, DumpResult } from './useDump';

type ResultTable = DumpResult['tables'][number];

// --- vista previa ----------------------------------------------------------------------------------------------

type PreviewFilter = 'all' | 'issues' | 'missing' | 'cycle' | 'notEmpty';

function previewNotes(table: DumpPreviewTable, t: TFunction): string {
  return [
    table.skipped_columns.length
      ? t('dump.preview.skipped', { columns: table.skipped_columns.join(', ') })
      : '',
    table.missing_target_columns.length
      ? t('dump.preview.required', { columns: table.missing_target_columns.join(', ') })
      : '',
    table.outside_references.length
      ? t('dump.preview.outside', { tables: table.outside_references.join(', ') })
      : '',
  ]
    .filter(Boolean)
    .join(' · ');
}

/** Orden de carga de la vista previa: contadores que filtran, tabla paginada y CSV. */
export function PreviewTables({ preview, runId }: { preview: DumpPreview; runId: string }) {
  const { t } = useTranslation();
  const truncate = preview.truncate_target;
  const matchers: Record<PreviewFilter, (x: DumpPreviewTable) => boolean> = {
    all: () => true,
    issues: (x) => previewHasIssues(x, truncate),
    missing: (x) => x.target_table === null,
    cycle: (x) => x.in_cycle,
    notEmpty: (x) => !truncate && (x.target_rows ?? 0) > 0,
  };
  const count = (filter: PreviewFilter) => preview.tables.filter(matchers[filter]).length;
  const [filter, setFilter] = useState<PreviewFilter>(
    preview.tables.length > ISSUES_FIRST_FROM && count('issues') > 0 ? 'issues' : 'all',
  );
  const rows = preview.tables.filter(matchers[filter]);
  const tile = (key: PreviewFilter, label: string, color?: string) => ({
    key,
    label,
    value: count(key),
    color,
    active: filter === key,
    onClick: () => setFilter(filter === key && key !== 'all' ? 'all' : key),
  });

  // Estimadas con las estadísticas del motor (util_bbdd 9.1.0): «≈ N» con la explicación en el título.
  const rowsCell = (rows: number | null, estimated: boolean) =>
    estimated && rows !== null ? (
      <span title={t('dump.preview.estimatedHint')}>{t('dump.preview.estimated', { rows })}</span>
    ) : (
      rows
    );
  const headers = [
    '#',
    t('dump.preview.table'),
    t('dump.preview.sourceRows'),
    t('dump.preview.targetRows'),
    t('dump.preview.notes'),
  ];
  const csvRow = (x: DumpPreviewTable): CsvCell[] => [
    x.position + 1,
    x.table,
    x.source_rows,
    x.target_table === null ? t('dump.preview.noTarget') : x.target_rows,
    previewNotes(x, t),
  ];
  const columns: Column<DumpPreviewTable>[] = [
    { key: 'position', header: '#', cell: (x) => x.position + 1, sortable: true, value: (x) => x.position },
    {
      key: 'table',
      header: headers[1] ?? '',
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: (x) => x.table,
      cell: (x) => (
        <>
          {x.table}
          {x.in_cycle && (
            <Badge ml="xs" variant="light" color="grape" {...NO_CLIP_BADGE}>
              {t('dump.preview.inCycle')}
            </Badge>
          )}
        </>
      ),
    },
    {
      key: 'source',
      header: headers[2] ?? '',
      nowrap: true,
      sortable: true,
      value: (x) => x.source_rows,
      cell: (x) => rowsCell(x.source_rows, x.source_rows_estimated ?? false),
    },
    {
      key: 'target',
      header: headers[3] ?? '',
      nowrap: true,
      sortable: true,
      value: (x) => x.target_rows,
      cell: (x) =>
        x.target_table === null
          ? t('dump.preview.noTarget')
          : rowsCell(x.target_rows, x.target_rows_estimated ?? false),
    },
    { key: 'notes', header: headers[4] ?? '', cell: (x) => previewNotes(x, t) },
  ];

  return (
    <>
      <StatTiles
        cols={5}
        tiles={[
          tile('all', t('dump.preview.filters.all')),
          tile('issues', t('dump.preview.filters.issues'), count('issues') ? 'orange' : undefined),
          tile('missing', t('dump.preview.missing')),
          tile('cycle', t('dump.preview.filters.cycle')),
          ...(truncate ? [] : [tile('notEmpty', t('dump.preview.filters.notEmpty'))]),
        ]}
      />
      <DataTable
        mode="client"
        rows={rows}
        rowKey={(x) => x.table}
        columns={columns}
        label={t('dump.preview.order')}
        searchLabel={t('dump.preview.search')}
        empty={t('dump.preview.noneInFilter')}
        toolbar={
          <CsvButtons
            headers={headers}
            filtered={rows.map(csvRow)}
            all={preview.tables.map(csvRow)}
            filename={`vista_previa_volcado_${runId}`}
          />
        }
      />
    </>
  );
}

// --- resultado -------------------------------------------------------------------------------------------------

/** Con signo: «+3» filas de más, «−1» de menos. */
const signed = (value: number) => (value > 0 ? `+${value}` : `−${Math.abs(value)}`);

type ResultFilter = 'all' | 'issues' | 'error' | 'rejected' | 'difference';

/** Tablas del resultado del volcado: contadores que filtran, tabla paginada y CSV. */
export function ResultTables({
  result,
  runId,
  statusBadge,
}: {
  result: DumpResult;
  runId: string;
  statusBadge: (table: ResultTable) => ReactNode;
}) {
  const { t } = useTranslation();
  const matchers: Record<ResultFilter, (x: ResultTable) => boolean> = {
    all: () => true,
    issues: (x) => x.status !== 'success' || (x.rows_rejected ?? 0) > 0 || Boolean(x.row_difference),
    error: (x) => x.status === 'error',
    rejected: (x) => (x.rows_rejected ?? 0) > 0,
    difference: (x) => Boolean(x.row_difference),
  };
  const count = (filter: ResultFilter) => result.tables.filter(matchers[filter]).length;
  const [filter, setFilter] = useState<ResultFilter>(
    result.tables.length > ISSUES_FIRST_FROM && count('issues') > 0 ? 'issues' : 'all',
  );
  const rows = result.tables.filter(matchers[filter]);
  const tile = (key: ResultFilter, label: string, color?: string) => ({
    key,
    label,
    value: count(key),
    color,
    active: filter === key,
    onClick: () => setFilter(filter === key && key !== 'all' ? 'all' : key),
  });

  // La columna solo aparece si se pidió la copia en el servidor (util_bbdd 9.6.0 dice qué pasó en cada tabla).
  const copyAsked = result.tables.some((x) => x.server_copy);
  const copyLabel = (x: ResultTable) => (x.server_copy ? t(`dump.result.copy.${x.server_copy}`) : '');
  const headers = [
    t('dump.preview.table'),
    t('runs.statusLabel'),
    t('dump.result.source'),
    t('dump.result.before'),
    t('dump.result.after'),
    t('dump.result.rejected'),
    t('dump.result.difference'),
    ...(copyAsked ? [t('dump.result.serverCopy')] : []),
    t('dump.result.error'),
  ];
  const csvRow = (x: ResultTable): CsvCell[] => [
    x.table,
    t(`dump.result.status.${x.status}`),
    x.source_rows,
    x.target_rows_before,
    x.target_rows_after,
    x.rows_rejected,
    x.row_difference ?? null,
    ...(copyAsked ? [copyLabel(x)] : []),
    x.error,
  ];
  const numeric = (key: string, header: string, value: (x: ResultTable) => number | null | undefined) => ({
    key,
    header,
    nowrap: true,
    sortable: true,
    value,
    cell: (x: ResultTable) => value(x) ?? '',
  });
  const columns: Column<ResultTable>[] = [
    {
      key: 'table',
      header: headers[0] ?? '',
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: (x) => x.table,
      cell: (x) => x.table,
    },
    {
      key: 'status',
      header: headers[1] ?? '',
      nowrap: true,
      sortable: true,
      value: (x) => x.status,
      cell: statusBadge,
    },
    numeric('source', headers[2] ?? '', (x) => x.source_rows),
    numeric('before', headers[3] ?? '', (x) => x.target_rows_before),
    numeric('after', headers[4] ?? '', (x) => x.target_rows_after),
    numeric('rejected', headers[5] ?? '', (x) => x.rows_rejected || null),
    {
      key: 'difference',
      header: t('dump.result.difference'),
      nowrap: true,
      sortable: true,
      value: (x) => x.row_difference ?? null,
      cell: (x) => (x.row_difference ? signed(x.row_difference) : ''),
    },
    ...(copyAsked
      ? [{ key: 'copy', header: t('dump.result.serverCopy'), cell: copyLabel } satisfies Column<ResultTable>]
      : []),
    { key: 'error', header: t('dump.result.error'), cell: (x) => x.error },
  ];

  return (
    <>
      <StatTiles
        tiles={[
          tile('all', t('dump.result.filters.all')),
          tile('issues', t('dump.result.filters.issues'), count('issues') ? 'orange' : undefined),
          tile('error', t('dump.result.filters.error'), count('error') ? 'red' : undefined),
          tile('rejected', t('dump.result.filters.rejected')),
          ...(count('difference') ? [tile('difference', t('dump.result.filters.difference'), 'orange')] : []),
        ]}
      />
      <DataTable
        mode="client"
        rows={rows}
        rowKey={(x) => x.table}
        columns={columns}
        label={t('dump.result.tables')}
        searchLabel={t('dump.preview.search')}
        empty={t('dump.preview.noneInFilter')}
        toolbar={
          <CsvButtons
            headers={headers}
            filtered={rows.map(csvRow)}
            all={result.tables.map(csvRow)}
            filename={`resultado_volcado_${runId}`}
          />
        }
      />
    </>
  );
}
