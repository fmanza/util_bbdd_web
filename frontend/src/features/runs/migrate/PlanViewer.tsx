import { Alert, Stack, Table, Tabs, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { SHORT_LIST } from '../../../components/tableState';
import { DownloadButton } from '../results/DownloadBar';
import { ExcelBook, ExcelMissing } from '../results/ExcelBook';
import { isMigrationScript } from '../results/promotedArtifacts';
import { ResultSection } from '../results/ResultSection';
import { StatTiles } from '../results/StatTiles';
import { TableFilterSummary } from '../TableFilterSummary';
import type { RunDetail } from '../useRuns';
import { ApplyPanel } from './ApplyPanel';
import { ColumnChoices } from './ColumnChoices';
import {
  ScriptView,
  TablesBrowser,
  type WarningFilter,
  WarningsSummary,
  WarningsTable,
} from './PlanSections';
import { type FkMismatch, usePlan } from './useMigrate';
import { operationTopic } from '../../../help/helpMap';

const fkKey = (m: FkMismatch) => `${m.table}.${m.column}.${m.foreign_key}`;
const fkColumn = (m: FkMismatch) => `${m.table}.${m.column} (${m.column_type})`;
const fkReference = (m: FkMismatch) => `${m.ref_table}.${m.ref_column} (${m.ref_type})`;

export function FkMismatches({ items, blocking }: { items: FkMismatch[]; blocking: boolean }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  return (
    <Alert
      color={blocking ? 'red' : 'yellow'}
      title={t(blocking ? 'migrate.fk.blockingTitle' : 'migrate.fk.title')}
    >
      <Stack gap="xs">
        <Text size="sm">{t(blocking ? 'migrate.fk.blocking' : 'migrate.fk.warning')}</Text>
        {items.length > SHORT_LIST ? (
          <DataTable
            mode="client"
            rows={items}
            rowKey={fkKey}
            columns={[
              {
                key: 'column',
                header: t('migrate.column'),
                rowHeader: true,
                sortable: true,
                searchable: true,
                value: fkColumn,
                cell: fkColumn,
              },
              {
                key: 'reference',
                header: t('migrate.fk.reference'),
                sortable: true,
                searchable: true,
                value: fkReference,
                cell: fkReference,
              },
            ]}
            label={t('migrate.fk.title')}
            searchLabel={t('migrate.fk.search')}
            empty={t('table.noMatches')}
          />
        ) : (
          <Table withTableBorder aria-label={t('migrate.fk.title')}>
            <Table.Tbody>
              {items.map((m) => (
                <Table.Tr key={fkKey(m)}>
                  <Table.Td>{fkColumn(m)}</Table.Td>
                  <Table.Td>→</Table.Td>
                  <Table.Td>{fkReference(m)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Stack>
    </Alert>
  );
}

/** Visor de un plan `migrate_plan` y panel para aplicarlo (Fase 7, ADR-008). */
export function PlanViewer({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const plan = usePlan(run.id, true);
  // Script completo (`migracion_<motor>.sql`): descarga principal de la sección; sale de Artefactos (ADR-016).
  const script = run.artifacts.find(isMigrationScript);
  // Pestaña y filtro de los avisos: el resumen los cambia con «Ver» (ADR-016: agrupar antes que listar 1 258 avisos).
  const [tab, setTab] = useState('summary');
  const [filter, setFilter] = useState<WarningFilter>({
    severity: 'all',
    category: '',
    message: '',
    code: '',
  });
  // Tipos elegidos por columna: aquí y no en su pestaña, que se desmonta al cambiar a otra.
  const [columnTypes, setColumnTypes] = useState<Record<string, string> | null>(null);
  const eligible = plan.data?.warnings?.filter((w) => w.code === 'TYPE_CHOICE_AVAILABLE').length ?? 0;
  return (
    <ResultSection
      id="run-plan"
      help={operationTopic('migrate_plan')}
      title={t('migrate.title')}
      actions={
        <>
          <ExcelBook run={run} content="plan" />
          {script && (
            <DownloadButton runId={run.id} artifact={script} label={t('migrate.downloadScript')} primary />
          )}
        </>
      }
    >
      {plan.isPending && <Loading size="sm" />}
      {plan.isError && <ErrorAlert error={plan.error} />}
      {plan.data && (
        <>
          <Text size="sm">
            {t('migrate.route', {
              source: plan.data.source_engine,
              schema: plan.data.source_schema,
              target: plan.data.target_engine,
            })}
          </Text>
          <StatTiles
            cols={5}
            tiles={[
              { key: 'tables', label: t('migrate.stats.tables'), value: plan.data.tables?.length ?? 0 },
              { key: 'statements', label: t('migrate.stats.statements'), value: plan.data.statements.length },
              {
                key: 'errors',
                label: t('migrate.severities.ERROR'),
                value: plan.data.error_count,
                color: plan.data.error_count ? 'red' : undefined,
              },
              { key: 'warnings', label: t('migrate.severities.WARNING'), value: plan.data.warning_count },
              { key: 'info', label: t('migrate.severities.INFO'), value: plan.data.info_count },
            ]}
          />
          {plan.data.error_count > 0 && (
            <Alert color="red" title={t('migrate.blockedTitle')}>
              {t('migrate.blocked')}
            </Alert>
          )}
          <ExcelMissing excel={plan.data.excel} />
          <TableFilterSummary filter={plan.data.filter} frontier={plan.data.frontier} />
          {Object.keys(plan.data.type_overrides ?? {}).length > 0 && (
            // 2.8.0 (util_bbdd 6.0.0): tipos destino elegidos en el formulario; cada columna lleva su aviso
            <Text size="sm">
              <Text span fw={500}>
                {t('runs.types.chosen')}:
              </Text>{' '}
              {Object.entries(plan.data.type_overrides ?? {})
                .map(([source, target]) => `${source} → ${target}`)
                .join(', ')}
            </Text>
          )}
          {Object.keys(plan.data.column_overrides ?? {}).length > 0 && (
            // 3.3.0 (util_bbdd 9.1.0): tipos destino elegidos por columna
            <Text size="sm">
              <Text span fw={500}>
                {t('migrate.columnTypes.chosen')}:
              </Text>{' '}
              {Object.entries(plan.data.column_overrides ?? {})
                .map(([column, target]) => `${column} → ${target}`)
                .join(', ')}
            </Text>
          )}
          <FkMismatches items={plan.data.fk_mismatches ?? []} blocking={plan.data.fk_blocking ?? false} />
          <Tabs value={tab} onChange={(value) => setTab(value ?? 'summary')} keepMounted={false}>
            <Tabs.List>
              <Tabs.Tab value="summary">{t('migrate.tabs.summary')}</Tabs.Tab>
              <Tabs.Tab value="warnings">
                {t('migrate.tabs.warnings')} ({plan.data.warnings?.length ?? 0})
              </Tabs.Tab>
              <Tabs.Tab value="tables">
                {t('migrate.tabs.tables')} ({plan.data.tables?.length ?? 0})
              </Tabs.Tab>
              {eligible > 0 && (
                <Tabs.Tab value="columnTypes">
                  {t('migrate.tabs.columnTypes')} ({eligible})
                </Tabs.Tab>
              )}
              <Tabs.Tab value="script">
                {t('migrate.tabs.script', { count: plan.data.statements.length })}
              </Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="summary" pt="sm">
              <WarningsSummary
                warnings={plan.data.warnings ?? []}
                onShow={(next) => {
                  setFilter(next);
                  setTab('warnings');
                }}
              />
            </Tabs.Panel>
            <Tabs.Panel value="warnings" pt="sm">
              <WarningsTable
                warnings={plan.data.warnings ?? []}
                filter={filter}
                onFilter={setFilter}
                runId={run.id}
              />
            </Tabs.Panel>
            <Tabs.Panel value="tables" pt="sm">
              <TablesBrowser plan={plan.data} />
            </Tabs.Panel>
            <Tabs.Panel value="columnTypes" pt="sm">
              <ColumnChoices run={run} plan={plan.data} selection={columnTypes} onSelect={setColumnTypes} />
            </Tabs.Panel>
            <Tabs.Panel value="script" pt="sm">
              <ScriptView runId={run.id} script={script} />
            </Tabs.Panel>
          </Tabs>
          <ApplyPanel run={run} plan={plan.data} />
        </>
      )}
    </ResultSection>
  );
}
