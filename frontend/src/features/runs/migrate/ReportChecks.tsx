import { Alert, Badge, List, Stack, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import type { Column } from '../../../components/tableState';
import { NO_CLIP_BADGE } from '../results/badges';
import type { MigrationReport, MissingReference, StatementFailure, UndoReport } from './useMigrate';

/** Piezas del informe de una migración que llegan con la 3.15.0: destino comprobado, fallos con su causa y borrado. */

const pair = (charset?: string | null, collation?: string | null) =>
  [charset, collation].filter(Boolean).join(' / ') || '—';

/** Charset y collation que llevarán las tablas, de dónde salen y si caben los textos. */
export function TextSettings({ text }: { text: NonNullable<MigrationReport['text']> }) {
  const { t } = useTranslation();
  // En los motores sin charset por tabla (`null`), lo que manda es la collation.
  const origin = text.charset ? text.charset_origin : text.collation_origin;
  return (
    <Stack gap="xs">
      <Text size="sm">
        {t(`migrate.report.text.${origin}`, { text: pair(text.charset, text.collation) })}
      </Text>
      {text.exists === false && (
        <Alert color="red" title={t('migrate.report.text.missingTitle')}>
          {t('migrate.report.text.missing')}
        </Alert>
      )}
      {text.unicode === false && (
        <Alert color="yellow" title={t('migrate.report.text.notUnicodeTitle')}>
          {t('migrate.report.text.notUnicode')}
        </Alert>
      )}
    </Stack>
  );
}

const referenceName = (r: MissingReference) =>
  `${r.ref_schema ? `${r.ref_schema}.` : ''}${r.ref_table}${r.ref_columns.length > 0 ? ` (${r.ref_columns.join(', ')})` : ''}`;

/** Claves foráneas que el destino no puede crear porque falta lo que referencian. */
export function MissingReferences({ items }: { items: readonly MissingReference[] }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  return (
    <Alert color="yellow" title={t('migrate.report.missing.title', { count: items.length })}>
      <Stack gap="xs">
        <Text size="sm">{t('migrate.report.missing.body')}</Text>
        <ReferenceTable items={items} label={t('migrate.report.missing.label')} />
      </Stack>
    </Alert>
  );
}

function ReferenceTable({ items, label }: { items: readonly MissingReference[]; label: string }) {
  const { t } = useTranslation();
  return (
    <Table.ScrollContainer minWidth={560}>
      <Table withTableBorder aria-label={label}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('migrate.report.missing.key')}</Table.Th>
            <Table.Th>{t('migrate.report.missing.references')}</Table.Th>
            <Table.Th>{t('migrate.report.missing.reason')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {items.map((r) => (
            <Table.Tr key={`${r.table}.${r.constraint}`}>
              <Table.Td>
                {r.table}.{r.constraint}
              </Table.Td>
              <Table.Td>{referenceName(r)}</Table.Td>
              <Table.Td>
                <Text size="sm">{t(`migrate.report.missing.reasons.${r.reason}`)}</Text>
                {r.detail && (
                  <Text size="xs" c="dimmed">
                    {r.detail}
                  </Text>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/** Claves e índices de texto que pasan del límite del motor con el charset de destino. */
export function LongKeys({ items }: { items: MigrationReport['long_keys'] }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  const rejected = items.some((k) => k.effect === 'rejected');
  return (
    <Alert color={rejected ? 'red' : 'yellow'} title={t('migrate.report.longKeys.title')}>
      <List size="sm">
        {items.map((k) => (
          <List.Item key={`${k.table}.${k.key}`}>
            {t(`migrate.report.longKeys.${k.effect}`, {
              key: `${k.table}.${k.key}`,
              columns: k.columns.join(', '),
              size: k.size,
              limit: k.limit,
            })}
          </List.Item>
        ))}
      </List>
    </Alert>
  );
}

/** Sentencias que fallaron, con la causa que da el servidor y las que son consecuencia de otra. */
export function Failures({ items }: { items: readonly StatementFailure[] }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  const columns: Column<StatementFailure>[] = [
    {
      key: 'position',
      header: t('migrate.report.failures.position'),
      value: (f) => f.position,
      cell: (f) => f.position,
      sortable: true,
      searchable: true,
    },
    {
      key: 'statement',
      header: t('migrate.report.failures.statement'),
      value: (f) => f.statement,
      searchable: true,
      cell: (f) => (
        <Text
          size="sm"
          ff="monospace"
          style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}
          lineClamp={6}
        >
          {f.statement}
        </Text>
      ),
    },
    {
      key: 'error',
      header: t('migrate.report.failures.error'),
      value: (f) => `${f.error} ${f.detail ?? ''}`,
      searchable: true,
      cell: (f) => (
        <Stack gap={4} align="flex-start">
          {f.caused_by != null && (
            <Badge color="gray" variant="light" style={NO_CLIP_BADGE}>
              {t('migrate.report.failures.causedBy', { n: f.caused_by })}
            </Badge>
          )}
          <Text size="sm">{f.error}</Text>
          {f.detail && (
            <Text size="sm" fw={600}>
              {t('migrate.report.failures.cause', { detail: f.detail })}
            </Text>
          )}
        </Stack>
      ),
    },
  ];
  return (
    <Stack gap="xs">
      <Text size="sm" fw={600}>
        {t('migrate.report.failures.title', { count: items.length })}
      </Text>
      <DataTable
        mode="client"
        rows={items}
        rowKey={(f) => f.position}
        columns={columns}
        label={t('migrate.report.failures.label')}
        searchLabel={t('migrate.report.failures.search')}
        empty={t('migrate.report.failures.none')}
      />
    </Stack>
  );
}

/** Claves que no se crearon a propósito: su SQL está en `pendientes.sql`. */
export function SkippedKeys({ items }: { items: MigrationReport['skipped'] }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  return (
    <Alert color="yellow" title={t('migrate.report.skipped.title', { count: items.length })}>
      <Stack gap="xs">
        <Text size="sm">{t('migrate.report.skipped.body')}</Text>
        <ReferenceTable items={items.map((s) => s.reference)} label={t('migrate.report.skipped.label')} />
      </Stack>
    </Alert>
  );
}

interface UndoRow {
  kind: string;
  name: string;
  reason: string | null;
  detail: string;
}

/** Lo borrado (o lo que se borraría) y lo que se queda, con su motivo. */
export function UndoObjects({ report }: { report: UndoReport }) {
  const { t } = useTranslation();
  const rows: UndoRow[] = [
    ...report.kept.map((o) => ({ ...o, reason: o.reason as string })),
    ...report.undone.map((o) => ({ ...o, reason: null, detail: '' })),
  ];
  const done = t(report.dry_run ? 'migrate.undo.willDrop' : 'migrate.undo.dropped');
  const result = (row: UndoRow) => (row.reason ? t('migrate.undo.kept') : done);
  const why = (row: UndoRow) => (row.reason ? t(`migrate.undo.reasons.${row.reason}`) : '');
  const kind = (row: UndoRow) => t(`migrate.undo.kinds.${row.kind}`, { defaultValue: row.kind });
  const columns: Column<UndoRow>[] = [
    {
      key: 'name',
      header: t('migrate.undo.object'),
      value: (r) => r.name,
      cell: (r) => r.name,
      sortable: true,
      searchable: true,
      rowHeader: true,
    },
    {
      key: 'kind',
      header: t('migrate.undo.kind'),
      value: kind,
      cell: kind,
      sortable: true,
      searchable: true,
      nowrap: true,
    },
    {
      key: 'result',
      header: t('migrate.undo.result'),
      value: result,
      sortable: true,
      searchable: true,
      nowrap: true,
      cell: (r) => (
        <Badge
          color={r.reason ? 'orange' : report.dry_run ? 'blue' : 'green'}
          variant="light"
          style={NO_CLIP_BADGE}
        >
          {result(r)}
        </Badge>
      ),
    },
    {
      key: 'reason',
      header: t('migrate.undo.reason'),
      value: (r) => `${why(r)} ${r.detail}`,
      searchable: true,
      cell: (r) => (
        <>
          <Text size="sm">{why(r)}</Text>
          {r.detail && (
            <Text size="xs" c="dimmed">
              {r.detail}
            </Text>
          )}
        </>
      ),
    },
  ];
  return (
    <Stack gap="xs">
      <Text size="sm">
        {t(report.dry_run ? 'migrate.undo.countsDry' : 'migrate.undo.counts', {
          undone: report.undone.length,
          kept: report.kept.length,
        })}
      </Text>
      {rows.length > 0 && (
        <DataTable
          mode="client"
          rows={rows}
          rowKey={(r) => `${r.kind}:${r.name}:${r.reason ?? ''}`}
          columns={columns}
          label={t('migrate.undo.objects')}
          searchLabel={t('migrate.undo.search')}
          empty={t('migrate.undo.noneInFilter')}
        />
      )}
      {report.cancelled && (
        <Alert color="orange" title={t('migrate.undo.cancelledTitle')}>
          {t('migrate.undo.cancelled')}
        </Alert>
      )}
      {report.error && (
        <Alert color="red" title={t('migrate.undo.errorTitle')}>
          {report.error}
        </Alert>
      )}
    </Stack>
  );
}
