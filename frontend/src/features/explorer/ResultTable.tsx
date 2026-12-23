import { Alert, Group, Stack, Text } from '@mantine/core';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../components/DataTable';
import type { Column } from '../../components/tableState';
import { CsvButtons } from '../runs/results/CsvButtons';
import type { QueryResult } from './useExplorer';

type Cell = QueryResult['rows'][number][number];
interface Row {
  index: number;
  cells: Cell[];
}

const DECIMAL = /^-?\d+(\.\d+)?(e[+-]?\d+)?$/i;
/** Ancho mínimo por columna: con muchas, la tabla se desplaza en horizontal en lugar de estrujarlas. */
const COLUMN_WIDTH = 130;

/** Los decimales llegan como texto (`"9.50"`): si toda la columna son números, se ordena como tal. */
function isNumeric(rows: QueryResult['rows'], column: number): boolean {
  return rows.every((row) => {
    const cell = row[column];
    return cell === null || typeof cell === 'number' || (typeof cell === 'string' && DECIMAL.test(cell));
  });
}

/** Resultado de una consulta: búsqueda, orden, páginas y CSV, y aviso si se recortó al límite. */
export function ResultTable({ result }: { result: QueryResult }) {
  const { t } = useTranslation();
  const rows = useMemo<Row[]>(() => result.rows.map((cells, index) => ({ index, cells })), [result.rows]);
  // La clave es la posición: una consulta puede devolver dos columnas con el mismo nombre.
  const columns = useMemo<Column<Row>[]>(
    () =>
      result.columns.map((header, index) => {
        const text = ({ cells }: Row) => {
          const cell = cells[index] ?? null;
          return typeof cell === 'boolean' ? String(cell) : cell;
        };
        const numeric = isNumeric(result.rows, index);
        return {
          key: String(index),
          header,
          sortable: true,
          searchable: true,
          value: text,
          ...(numeric
            ? {
                sortValue: (row: Row) => {
                  const cell = text(row);
                  return cell === null ? null : Number(cell);
                },
              }
            : {}),
          cell: (row) => {
            const cell = text(row);
            return (
              <Text span size="sm" ff="monospace" {...(cell === null ? { c: 'dimmed', fs: 'italic' } : {})}>
                {cell === null ? 'NULL' : cell}
              </Text>
            );
          },
        };
      }),
    [result.columns, result.rows],
  );
  return (
    <Stack gap="xs">
      <Text size="sm" aria-live="polite">
        {t('explorer.result.rows', { count: result.row_count, ms: result.duration_ms })}
      </Text>
      {result.truncated && (
        <Alert color="yellow">{t('explorer.result.truncated', { count: result.row_count })}</Alert>
      )}
      {result.columns.length === 0 ? (
        <Text c="dimmed">{t('explorer.result.noColumns')}</Text>
      ) : (
        <>
          <DataTable
            mode="client"
            rows={rows}
            rowKey={(row) => row.index}
            columns={columns}
            label={t('explorer.result.label')}
            searchLabel={t('explorer.result.search')}
            empty={t(rows.length === 0 ? 'explorer.result.empty' : 'table.noMatches')}
            minWidth={Math.max(640, result.columns.length * COLUMN_WIDTH)}
            toolbar={
              <CsvButtons
                headers={result.columns}
                filtered={result.rows}
                all={result.rows}
                filename="resultado_consulta"
              />
            }
          />
          <Group>
            <Text size="xs" c="dimmed">
              {t('explorer.result.textLimit')}
            </Text>
          </Group>
        </>
      )}
    </Stack>
  );
}
