import {
  Alert,
  Badge,
  Group,
  List,
  Loader,
  NativeSelect,
  Stack,
  Table,
  Tabs,
  Text,
  Title,
} from '@mantine/core';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { ScrollTable } from '../../../components/ScrollTable';
import { SHORT_LIST } from '../../../components/tableState';
import { ResultSection } from '../results/ResultSection';
import { NO_CLIP_BADGE } from '../results/badges';
import { MasterDetail } from '../results/MasterDetail';
import { StatTiles } from '../results/StatTiles';
import { DefinitionDiff } from './DefinitionDiff';
import { DiffEvolutionPanel } from './DiffEvolution';
import { type DiffStatus, type SchemaDiff, type TableDiff, useRunDiff } from './useDiff';
import { operationTopic } from '../../../help/helpMap';

const STATUS_COLORS: Record<DiffStatus, string> = { added: 'green', removed: 'red', modified: 'yellow' };
type StatusFilter = DiffStatus | 'all';

export function StatusBadge({ status }: { status: DiffStatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={STATUS_COLORS[status]} variant="light" {...NO_CLIP_BADGE}>
      {t(`diff.status.${status}`)}
    </Badge>
  );
}

function Rows({ table, headers, rows }: { table: string; headers: string[]; rows: ReactNode[][] }) {
  if (rows.length === 0) return null;
  return (
    <ScrollTable striped withTableBorder label={`${headers[0]}: ${table}`}>
      <Table.Thead>
        <Table.Tr>
          {headers.map((header) => (
            <Table.Th key={header}>{header}</Table.Th>
          ))}
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((cells, index) => (
          <Table.Tr key={index}>
            {cells.map((cell, column) => (
              <Table.Td key={column}>{cell}</Table.Td>
            ))}
          </Table.Tr>
        ))}
      </Table.Tbody>
    </ScrollTable>
  );
}

/** Columnas o sentencia de un índice; la sentencia ya dice si es único. */
function indexText(text = '', unique = false) {
  return unique && !text.includes('UNIQUE') ? `${text} (UNIQUE)` : text;
}

const NOT_COMPARED = [
  'TYPE_NOT_COMPARABLE',
  'NAME_CASE_COLLISION',
  'EXPRESSIONS_OTHER_ENGINE',
  'EXPRESSIONS_OTHER_VERSION',
  'DETAILS_UNAVAILABLE',
  'DEFINITION_UNAVAILABLE',
  'ROUTINES_UNAVAILABLE',
];

/** Clase de objeto que util_bbdd pone en `detail` de `OBJECTS_NOT_VISIBLE` (util_bbdd 10.5.0). */
const HIDDEN_KINDS = ['TABLES', 'VIEWS', 'ROUTINES'];

type NotComparedItem = NonNullable<SchemaDiff['not_compared']>[number];

/** Clave del texto de un elemento sin comparar: los objetos no visibles tienen uno por clase, con o sin nombres. */
function notComparedKey({ code, object_name, detail }: NotComparedItem): string {
  if (code === 'OBJECTS_NOT_VISIBLE') {
    const kind = HIDDEN_KINDS.includes(detail) ? detail : 'OTHER';
    return `diff.notCompared.hidden.${kind}${object_name ? '' : '_UNNAMED'}`;
  }
  return `diff.notCompared.codes.${NOT_COMPARED.includes(code) ? code : 'unknown'}`;
}

/** Lo que util_bbdd no ha podido comparar: sin este aviso, «Sin diferencias» diría más de lo que se sabe. */
function NotCompared({ items }: { items: NonNullable<SchemaDiff['not_compared']> }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  const rows = items.map((item, index) => ({
    index,
    object: item.object_name,
    reason: t(notComparedKey(item), {
      code: item.code,
      object: item.object_name,
      detail: item.detail,
      interpolation: { escapeValue: false },
    }),
  }));
  const label = t('diff.notCompared.title', { count: items.length });
  return (
    <Alert color="yellow" title={label}>
      <Text size="sm">{t('diff.notCompared.intro')}</Text>
      {rows.length > SHORT_LIST ? (
        <DataTable
          mode="client"
          rows={rows}
          rowKey={(row) => row.index}
          columns={[
            {
              key: 'object',
              header: t('diff.evolution.object'),
              rowHeader: true,
              sortable: true,
              searchable: true,
              value: (row) => row.object,
              cell: (row) => row.object,
            },
            {
              key: 'reason',
              header: t('diff.notCompared.reason'),
              sortable: true,
              searchable: true,
              value: (row) => row.reason,
              cell: (row) => row.reason,
            },
          ]}
          label={label}
          searchLabel={t('diff.notCompared.search')}
          empty={t('table.noMatches')}
        />
      ) : (
        <List size="sm">
          {rows.map((row) => (
            <List.Item key={row.index}>{row.reason}</List.Item>
          ))}
        </List>
      )}
    </Alert>
  );
}

function TableDetail({ table }: { table: TableDiff }) {
  const { t } = useTranslation();
  const [source, target] = [t('diff.source'), t('diff.target')];
  if (table.status !== 'modified') {
    return <Text size="sm">{t(`diff.tableOnly.${table.status}`)}</Text>;
  }
  return (
    <Stack>
      <Rows
        table={table.table_name}
        headers={[t('diff.column'), t('diff.attribute'), source, target]}
        rows={(table.column_diffs ?? []).map((c) => [
          c.column_name,
          t(`diff.attributes.${c.attribute}`),
          c.source_value,
          c.target_value,
        ])}
      />
      <Rows
        table={table.table_name}
        headers={[t('diff.index'), t('diff.state'), source, target]}
        rows={(table.index_diffs ?? []).map((i) => [
          i.index_name,
          <StatusBadge key="s" status={i.status} />,
          indexText(i.source_text || i.source_columns, i.source_unique),
          indexText(i.target_text || i.target_columns, i.target_unique),
        ])}
      />
      <Rows
        table={table.table_name}
        headers={[t('diff.foreignKey'), t('diff.state'), source, target]}
        rows={(table.fk_diffs ?? []).map((fk) => [
          fk.fk_name,
          <StatusBadge key="s" status={fk.status} />,
          fk.source_columns &&
            `${fk.source_columns} → ${fk.source_reference || fk.source_referred_table} (${fk.source_referred_columns})`,
          fk.target_columns &&
            `${fk.target_columns} → ${fk.target_reference || fk.target_referred_table} (${fk.target_referred_columns})`,
        ])}
      />
      <Rows
        table={table.table_name}
        headers={[t('diff.constraint'), t('diff.state'), source, target]}
        rows={(table.constraint_diffs ?? []).map((c) => [
          c.constraint_type === 'PRIMARY KEY' ? c.constraint_type : c.constraint_name || t('diff.unnamed'),
          <StatusBadge key="s" status={c.status} />,
          c.source_definition,
          c.target_definition,
        ])}
      />
      <Rows
        table={table.table_name}
        headers={[t('diff.comment'), source, target]}
        rows={(table.comment_diffs ?? []).map((c) => [
          c.column_name ?? t('diff.tableComment'),
          c.source_comment,
          c.target_comment,
        ])}
      />
    </Stack>
  );
}

interface Entry {
  name: string;
  status: DiffStatus;
  extra?: string | undefined;
  body: () => ReactNode;
}

/** Objetos de una pestaña en lista-detalle (ADR-016): con 600 tablas, una página de la lista y el detalle de una. */
function EntryList({ entries, status, label }: { entries: Entry[]; status: StatusFilter; label: string }) {
  const { t } = useTranslation();
  const visible = entries.filter((e) => status === 'all' || e.status === status);
  if (visible.length === 0) return <Text c="dimmed">{t('diff.noMatches')}</Text>;
  return (
    <MasterDetail
      items={visible}
      itemKey={(e) => `${e.name}-${e.extra ?? ''}`}
      itemLabel={(e) => e.name}
      itemDescription={(e) => e.extra}
      itemBadges={(e) => <StatusBadge status={e.status} />}
      renderDetail={(e) => (
        <Stack gap="sm">
          <Group gap="sm">
            <Title order={4}>{e.name}</Title>
            {e.extra && (
              <Text size="sm" c="dimmed">
                {e.extra}
              </Text>
            )}
            <StatusBadge status={e.status} />
          </Group>
          {e.body()}
        </Stack>
      )}
      listLabel={label}
      searchLabel={t('diff.filter')}
      letters
    />
  );
}

function counts(diff: SchemaDiff) {
  const tables = diff.table_diffs ?? [];
  return (['added', 'removed', 'modified'] as const).map((status) => ({
    status,
    count: tables.filter((table) => table.status === status).length,
  }));
}

function Viewer({
  diff,
  runId,
  projectId,
  evolution,
}: {
  diff: SchemaDiff;
  runId: string;
  projectId: number;
  evolution: boolean;
}) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<StatusFilter>('all');
  const tables: Entry[] = (diff.table_diffs ?? []).map((table) => ({
    name: table.table_name,
    status: table.status,
    extra:
      table.status === 'modified'
        ? t('diff.tableCounts', {
            columns: table.column_diffs?.length ?? 0,
            indexes: table.index_diffs?.length ?? 0,
            fks: table.fk_diffs?.length ?? 0,
            constraints: table.constraint_diffs?.length ?? 0,
          })
        : undefined,
    body: () => <TableDetail table={table} />,
  }));
  const views: Entry[] = (diff.view_diffs ?? []).map((view) => ({
    name: view.view_name,
    status: view.status,
    body: () => (
      <DefinitionDiff source={view.source_definition ?? ''} target={view.target_definition ?? ''} />
    ),
  }));
  const routines: Entry[] = (diff.routine_diffs ?? []).map((routine) => ({
    name: routine.routine_name,
    status: routine.status,
    extra: routine.routine_type,
    body: () => (
      <DefinitionDiff source={routine.source_definition ?? ''} target={routine.target_definition ?? ''} />
    ),
  }));

  return (
    <Stack>
      <Text size="sm">
        <strong>{t('diff.source')}:</strong> {diff.source_label} · <strong>{t('diff.target')}:</strong>{' '}
        {diff.target_label}
      </Text>
      <NotCompared items={diff.not_compared ?? []} />
      {!diff.has_differences ? (
        <Alert color="green" title={t('diff.identicalTitle')}>
          {t('diff.identical')}
        </Alert>
      ) : (
        <>
          <StatTiles
            tiles={[
              ...counts(diff).map(({ status: s, count }) => ({
                key: s,
                label: t(`diff.tablesStatus.${s}`),
                value: count,
                active: status === s,
                // Los contadores filtran las tres pestañas (ADR-016, regla 2); otro clic quita el filtro.
                onClick: () => setStatus(status === s ? 'all' : s),
              })),
              { key: 'leaves', label: t('diff.leaves'), value: diff.total_leaf_differences },
            ]}
          />
          <Text size="sm" c="dimmed">
            {t('diff.semantics')}
          </Text>
          <NativeSelect
            label={t('diff.state')}
            value={status}
            onChange={(event) => setStatus(event.currentTarget.value as StatusFilter)}
            data={[
              { value: 'all', label: t('diff.allStatuses') },
              ...(['added', 'removed', 'modified'] as const).map((s) => ({
                value: s,
                label: t(`diff.status.${s}`),
              })),
            ]}
            w={240}
          />
          <Tabs defaultValue="tables" keepMounted={false}>
            <Tabs.List>
              <Tabs.Tab value="tables">{t('diff.tabs.tables', { count: tables.length })}</Tabs.Tab>
              <Tabs.Tab value="views">{t('diff.tabs.views', { count: views.length })}</Tabs.Tab>
              <Tabs.Tab value="routines">{t('diff.tabs.routines', { count: routines.length })}</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="tables" pt="sm">
              <EntryList entries={tables} status={status} label={t('diff.lists.tables')} />
            </Tabs.Panel>
            <Tabs.Panel value="views" pt="sm">
              <EntryList entries={views} status={status} label={t('diff.lists.views')} />
            </Tabs.Panel>
            <Tabs.Panel value="routines" pt="sm">
              <EntryList entries={routines} status={status} label={t('diff.lists.routines')} />
            </Tabs.Panel>
          </Tabs>
        </>
      )}
      {evolution && <DiffEvolutionPanel runId={runId} projectId={projectId} />}
    </Stack>
  );
}

/**
 * Visor del diff de una ejecución `compare` terminada (Fase 6) o de los cambios de una documentación Markdown respecto
 * de la anterior (`changes.json`, mismo formato). La evolución entre fechas solo existe entre comparaciones.
 */
export function DiffViewer({
  runId,
  projectId,
  source = 'compare',
}: {
  runId: string;
  projectId: number;
  source?: 'compare' | 'documentation';
}) {
  const { t } = useTranslation();
  const diff = useRunDiff(runId, true);
  return (
    // En la documentación es una sección más, plegada como sus formatos (ADR-016); en la comparación, la principal.
    <ResultSection
      id={`run-diff-${source}`}
      title={t(source === 'compare' ? 'diff.title' : 'diff.documentationTitle')}
      defaultOpen={source === 'compare'}
      help={operationTopic(source === 'compare' ? 'compare' : 'documentation')}
    >
      {diff.isPending && <Loader size="sm" aria-label={t('common.loading')} />}
      {diff.isError && <ErrorAlert error={diff.error} />}
      {diff.data && (
        <Viewer diff={diff.data} runId={runId} projectId={projectId} evolution={source === 'compare'} />
      )}
    </ResultSection>
  );
}
