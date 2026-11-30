import { Alert, Badge, Group, Loader, NativeSelect, Stack, Table, Tabs, Text, Title } from '@mantine/core';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../../components/ErrorAlert';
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

function Rows({ headers, rows }: { headers: string[]; rows: ReactNode[][] }) {
  if (rows.length === 0) return null;
  return (
    <Table striped withTableBorder>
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
    </Table>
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
        headers={[t('diff.column'), t('diff.attribute'), source, target]}
        rows={(table.column_diffs ?? []).map((c) => [
          c.column_name,
          t(`diff.attributes.${c.attribute}`),
          c.source_value,
          c.target_value,
        ])}
      />
      <Rows
        headers={[t('diff.index'), t('diff.state'), source, target]}
        rows={(table.index_diffs ?? []).map((i) => [
          i.index_name,
          <StatusBadge key="s" status={i.status} />,
          `${i.source_columns}${i.source_unique ? ' (UNIQUE)' : ''}`,
          `${i.target_columns}${i.target_unique ? ' (UNIQUE)' : ''}`,
        ])}
      />
      <Rows
        headers={[t('diff.foreignKey'), t('diff.state'), source, target]}
        rows={(table.fk_diffs ?? []).map((fk) => [
          fk.fk_name,
          <StatusBadge key="s" status={fk.status} />,
          fk.source_columns &&
            `${fk.source_columns} → ${fk.source_referred_table}(${fk.source_referred_columns})`,
          fk.target_columns &&
            `${fk.target_columns} → ${fk.target_referred_table}(${fk.target_referred_columns})`,
        ])}
      />
      <Rows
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
