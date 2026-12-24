import {
  Badge,
  Button,
  Group,
  Loader,
  NativeSelect,
  Stack,
  Table,
  Text,
  Title,
  VisuallyHidden,
} from '@mantine/core';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import type { Column } from '../../../components/tableState';
import { NO_CLIP_BADGE } from '../results/badges';
import { CodeView } from '../results/CodeView';
import type { CsvCell } from '../results/csv';
import { CsvButtons } from '../results/CsvButtons';
import { DownloadButton } from '../results/DownloadBar';
import { MasterDetail } from '../results/MasterDetail';
import { type Artifact, useArtifactText } from '../useRuns';
import {
  groupKey,
  groupWarnings,
  SEVERITIES,
  SEVERITY_COLORS,
  type Severity,
  textHasProposals,
  warningText,
} from './planWarnings';
import type { MigrationPlan, PlanWarning } from './useMigrate';

type PlanTable = NonNullable<MigrationPlan['tables']>[number];

/** Filtro de la pestaña «Avisos»; el resumen lo fija al pulsar «Ver». */
export interface WarningFilter {
  severity: Severity | 'all';
  category: string;
  /** Mensaje exacto (al venir de un grupo del resumen por mensaje); vacío = cualquiera. */
  message: string;
  /** Código de util_bbdd (al venir de un grupo del resumen por código); vacío = cualquiera. */
  code: string;
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { t } = useTranslation();
  // Nunca se recorta (ADR-016, regla 6).
  return (
    <Badge color={SEVERITY_COLORS[severity]} variant="light" {...NO_CLIP_BADGE}>
      {t(`migrate.severities.${severity}`)}
    </Badge>
  );
}

const objectName = (w: PlanWarning) => (w.column ? `${w.table}.${w.column}` : (w.table ?? ''));

// --- resumen ----------------------------------------------------------------------------------------------------

export function WarningsSummary({
  warnings,
  onShow,
}: {
  warnings: readonly PlanWarning[];
  onShow: (filter: WarningFilter) => void;
}) {
  const { t } = useTranslation();
  const groups = useMemo(() => groupWarnings(warnings), [warnings]);
  if (warnings.length === 0) return <Text c="dimmed">{t('migrate.noWarnings')}</Text>;
  return (
    <Stack gap="xs">
      <Text size="sm" c="dimmed">
        {t('migrate.summary.intro', { count: warnings.length, groups: groups.length })}
      </Text>
      <Table.ScrollContainer minWidth={640}>
        <Table striped withTableBorder aria-label={t('migrate.summary.title')}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th style={{ whiteSpace: 'nowrap' }}>{t('migrate.severity')}</Table.Th>
              <Table.Th>{t('migrate.category')}</Table.Th>
              <Table.Th style={{ whiteSpace: 'nowrap' }}>{t('migrate.summary.count')}</Table.Th>
              <Table.Th>{t('migrate.summary.sample')}</Table.Th>
              <Table.Th>
                <VisuallyHidden>{t('migrate.summary.actions')}</VisuallyHidden>
              </Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {groups.map((g) => (
              <Table.Tr key={groupKey(g)}>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  <SeverityBadge severity={g.severity} />
                </Table.Td>
                <Table.Td>
                  {g.category}
                  {g.code && (
                    <Text size="xs" c="dimmed">
                      {g.code}
                    </Text>
                  )}
                </Table.Td>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  {t('migrate.summary.countValue', { count: g.count, tables: g.tables })}
                </Table.Td>
                <Table.Td>
                  <Text size="sm">{warningText(t, g.sample)}</Text>
                  {g.sample.proposals.length > 0 && !textHasProposals(g.sample) && (
                    <Text size="xs" c="dimmed">
                      {t('migrate.summary.proposals', { proposals: g.sample.proposals.join(' · ') })}
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>
                  <Button
                    size="compact-xs"
                    variant="subtle"
                    onClick={() =>
                      onShow({
                        severity: g.severity,
                        category: g.category,
                        message: g.message ?? '',
                        code: g.code ?? '',
                      })
                    }
                    aria-label={t('migrate.summary.showLabel', { category: g.category })}
                  >
                    {t('migrate.summary.show')}
                  </Button>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Stack>
  );
}

// --- avisos -----------------------------------------------------------------------------------------------------

export function WarningsTable({
  warnings,
  filter,
  onFilter,
  runId,
}: {
  warnings: readonly PlanWarning[];
  filter: WarningFilter;
  onFilter: (filter: WarningFilter) => void;
  runId: string;
}) {
  const { t } = useTranslation();
  const categories = useMemo(() => [...new Set(warnings.map((w) => w.category))].sort(), [warnings]);
  // Clave de fila por posición: dos avisos pueden ser idénticos (misma columna y mensaje) y React los mezclaría.
  const position = useMemo(() => new Map(warnings.map((w, i) => [w, i])), [warnings]);
  const rows = warnings.filter(
    (w) =>
      (filter.severity === 'all' || w.severity === filter.severity) &&
      (!filter.category || w.category === filter.category) &&
      (!filter.message || w.message === filter.message) &&
      (!filter.code || w.code === filter.code),
  );
  const headers = [t('migrate.severity'), t('migrate.object'), t('migrate.category'), t('migrate.message')];
  const csvRow = (w: PlanWarning): CsvCell[] => [
    t(`migrate.severities.${w.severity}`),
    objectName(w),
    w.category,
    warningText(t, w),
  ];
  const columns: Column<PlanWarning>[] = [
    {
      key: 'severity',
      header: headers[0] ?? '',
      nowrap: true,
      sortable: true,
      value: (w) => SEVERITIES.indexOf(w.severity),
      cell: (w) => <SeverityBadge severity={w.severity} />,
    },
    {
      key: 'object',
      header: headers[1] ?? '',
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: objectName,
      cell: objectName,
    },
    {
      key: 'category',
      header: headers[2] ?? '',
      sortable: true,
      searchable: true,
      value: (w) => w.category,
      cell: (w) => w.category,
    },
    {
      key: 'message',
      header: headers[3] ?? '',
      searchable: true,
      value: (w) => warningText(t, w),
      cell: (w) => warningText(t, w),
    },
  ];
  if (warnings.length === 0) return <Text c="dimmed">{t('migrate.noWarnings')}</Text>;
  return (
    <DataTable
      mode="client"
      rows={rows}
      rowKey={(w) => position.get(w) ?? objectName(w)}
      columns={columns}
      label={t('migrate.tabs.warnings')}
      searchLabel={t('migrate.searchWarnings')}
      empty={t('migrate.noneInFilter')}
      toolbar={
        <Group gap="xs" align="flex-end" wrap="wrap">
          <NativeSelect
            label={t('migrate.severity')}
            value={filter.severity}
            onChange={(event) =>
              onFilter({ ...filter, severity: event.currentTarget.value as Severity | 'all' })
            }
            data={[
              { value: 'all', label: t('migrate.allSeverities') },
              ...SEVERITIES.map((s) => ({ value: s, label: t(`migrate.severities.${s}`) })),
            ]}
            w={180}
          />
          <NativeSelect
            label={t('migrate.category')}
            value={filter.category}
            onChange={(event) =>
              onFilter({ ...filter, category: event.currentTarget.value, message: '', code: '' })
            }
            data={[{ value: '', label: t('migrate.allCategories') }, ...categories]}
            w={220}
          />
          <CsvButtons
            headers={headers}
            filtered={rows.map(csvRow)}
            all={warnings.map(csvRow)}
            filename={`avisos_migracion_${runId}`}
          />
          {filter.message && (
            <Group gap={4} wrap="nowrap" style={{ minWidth: 0 }}>
              <Text size="xs" c="dimmed" truncate="end" maw={360} title={filter.message}>
                {t('migrate.messageFilter', { message: filter.message })}
              </Text>
              <Button size="compact-xs" variant="subtle" onClick={() => onFilter({ ...filter, message: '' })}>
                {t('migrate.clearMessage')}
              </Button>
            </Group>
          )}
          {filter.code && (
            <Group gap={4} wrap="nowrap">
              <Text size="xs" c="dimmed">
                {t('migrate.codeFilter', { code: filter.code })}
              </Text>
              <Button size="compact-xs" variant="subtle" onClick={() => onFilter({ ...filter, code: '' })}>
                {t('migrate.clearMessage')}
              </Button>
            </Group>
          )}
        </Group>
      }
    />
  );
}

// --- tablas -----------------------------------------------------------------------------------------------------

function TableDetail({ table, warnings }: { table: PlanTable; warnings: readonly PlanWarning[] }) {
  const { t } = useTranslation();
  const own = warnings.filter((w) => w.table === table.name);
  return (
    <Stack gap="sm">
      <Title order={4}>{table.name}</Title>
      {table.original_name && table.original_name !== table.name && (
        <Text size="xs" c="dimmed">
          {t('migrate.tableDetail.original', { name: table.original_name })}
        </Text>
      )}
      <Table.ScrollContainer minWidth={520}>
        <Table striped withTableBorder aria-label={t('migrate.tableDetail.columns', { table: table.name })}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('migrate.column')}</Table.Th>
              <Table.Th>{t('migrate.sourceType')}</Table.Th>
              <Table.Th>{t('migrate.targetType')}</Table.Th>
              <Table.Th>{t('migrate.nullable')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(table.columns ?? []).map((col) => (
              <Table.Tr key={col.name}>
                <Table.Td>
                  {col.name}
                  {table.primary_key?.includes(col.name) ? ' (PK)' : ''}
                  {col.omit ? ` — ${t('migrate.omitted')}` : ''}
                </Table.Td>
                <Table.Td>{col.source_type}</Table.Td>
                <Table.Td>{col.target_type}</Table.Td>
                <Table.Td>{col.nullable ? t('common.yes') : t('common.no')}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Title order={5}>{t('migrate.tableDetail.warnings', { count: own.length })}</Title>
      {own.length === 0 ? (
        <Text size="sm" c="dimmed">
          {t('migrate.tableDetail.noWarnings')}
        </Text>
      ) : (
        <Stack gap={6} component="ul" m={0} p={0} style={{ listStyle: 'none' }}>
          {own.map((w, index) => (
            <Group key={index} component="li" gap="xs" wrap="nowrap" align="flex-start">
              <SeverityBadge severity={w.severity} />
              <Text size="sm">
                {w.column ? <strong>{w.column}: </strong> : null}
                {warningText(t, w)}
              </Text>
            </Group>
          ))}
        </Stack>
      )}
    </Stack>
  );
}

/** Contadores de avisos por tabla (para los distintivos de la lista). */
function warningsByTable(warnings: readonly PlanWarning[]): Map<string, Record<Severity, number>> {
  const result = new Map<string, Record<Severity, number>>();
  for (const w of warnings) {
    if (!w.table) continue;
    const counts = result.get(w.table) ?? { ERROR: 0, WARNING: 0, INFO: 0 };
    counts[w.severity] += 1;
    result.set(w.table, counts);
  }
  return result;
}

export function TablesBrowser({ plan }: { plan: MigrationPlan }) {
  const { t } = useTranslation();
  const warnings = useMemo(() => plan.warnings ?? [], [plan.warnings]);
  const counts = useMemo(() => warningsByTable(warnings), [warnings]);
  const tables = plan.tables ?? [];
  if (tables.length === 0) return <Text c="dimmed">{t('migrate.noTables')}</Text>;
  return (
    <MasterDetail
      items={tables}
      itemKey={(x) => x.name}
      itemLabel={(x) => x.name}
      itemDescription={(x) => t('migrate.columnsCount', { count: x.columns?.length ?? 0 })}
      itemBadges={(x) => {
        const c = counts.get(x.name);
        if (!c) return null;
        return (
          <Group gap={4} wrap="nowrap">
            {c.ERROR > 0 && (
              <Badge color="red" variant="light" size="sm">
                {c.ERROR}
              </Badge>
            )}
            {c.WARNING > 0 && (
              <Badge color="yellow" variant="light" size="sm">
                {c.WARNING}
              </Badge>
            )}
          </Group>
        );
      }}
      renderDetail={(x) => <TableDetail table={x} warnings={warnings} />}
      listLabel={t('migrate.tabs.tables')}
      searchLabel={t('migrate.searchTables')}
      letters
    />
  );
}

// --- script -----------------------------------------------------------------------------------------------------

/** Script completo (`migracion_<motor>.sql`) con resaltado; si pasa de 2 MB, la API responde 413 y se descarga. */
export function ScriptView({ runId, script }: { runId: string; script: Artifact | undefined }) {
  const { t } = useTranslation();
  const text = useArtifactText(runId, script ?? null);
  if (!script) return <Text c="dimmed">{t('migrate.noScript')}</Text>;
  return (
    <Stack gap="xs">
      <Group justify="space-between">
        <Text size="sm" c="dimmed">
          {t('migrate.scriptIntro')}
        </Text>
        <DownloadButton runId={runId} artifact={script} label={t('migrate.downloadScript')} />
      </Group>
      {text.isPending && <Loader size="sm" aria-label={t('common.loading')} />}
      {text.isError && <ErrorAlert error={text.error} />}
      {text.data !== undefined && (
        <CodeView
          code={text.data}
          language="sql"
          label={t('runs.artifactsBrowser.previewOf', { path: script.path })}
          height={560}
        />
      )}
    </Stack>
  );
}
