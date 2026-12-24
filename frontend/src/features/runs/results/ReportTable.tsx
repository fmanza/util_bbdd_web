import { Table } from '@mantine/core';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import { type Column, SHORT_LIST } from '../../../components/tableState';
import { CsvButtons } from './CsvButtons';

/**
 * Lista de un informe (ADR-016, regla 2): hasta {@link SHORT_LIST} filas, entera (`short` o una tabla simple); con más,
 * con búsqueda, orden, páginas y CSV. El CSV lleva el `value` de cada columna.
 */
export function ReportTable<T>({
  rows,
  rowKey,
  columns,
  label,
  searchLabel,
  filename,
  short,
}: {
  rows: readonly T[];
  rowKey: (row: T, index: number) => string | number;
  columns: Column<T>[];
  label: string;
  searchLabel: string;
  /** Nombre del CSV, sin extensión. */
  filename: string;
  /** Cómo se ven pocas filas, si no es en una tabla. */
  short?: ReactNode;
}) {
  const { t } = useTranslation();
  if (rows.length === 0) return null;
  if (rows.length <= SHORT_LIST) {
    return (
      short ?? (
        <Table.ScrollContainer minWidth={560}>
          <Table striped withTableBorder aria-label={label}>
            <Table.Thead>
              <Table.Tr>
                {columns.map((column) => (
                  <Table.Th key={column.key}>{column.header}</Table.Th>
                ))}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row, index) => (
                <Table.Tr key={rowKey(row, index)}>
                  {columns.map((column) => (
                    <Table.Td key={column.key}>{column.cell(row)}</Table.Td>
                  ))}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )
    );
  }
  const csv = rows.map((row) => columns.map((column) => column.value?.(row)));
  // La posición distingue filas iguales (dos sentencias con el mismo texto).
  const indexed = rows.map((row, index) => ({ row, index }));
  return (
    <DataTable
      mode="client"
      rows={indexed}
      rowKey={({ row, index }) => rowKey(row, index)}
      columns={columns.map(({ value, sortValue, cell, ...column }) => ({
        ...column,
        cell: ({ row }: { row: T }) => cell(row),
        ...(value ? { value: ({ row }: { row: T }) => value(row) } : {}),
        ...(sortValue ? { sortValue: ({ row }: { row: T }) => sortValue(row) } : {}),
      }))}
      label={label}
      searchLabel={searchLabel}
      empty={t('table.noMatches')}
      toolbar={
        <CsvButtons headers={columns.map((c) => c.header)} filtered={csv} all={csv} filename={filename} />
      }
    />
  );
}
