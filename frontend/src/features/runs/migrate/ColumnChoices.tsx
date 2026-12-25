import { Alert, Button, Group, NativeSelect, Stack, Text } from '@mantine/core';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import type { Column } from '../../../components/tableState';
import { useTypeChoices } from '../../engines/useEngines';
import { canRole } from '../../projects/useProjects';
import { type RunDetail, useLaunchRun } from '../useRuns';
import { alternativeLabel, choiceForProposals, columnKey, formatOverrides } from './typeOverrides';
import type { MigrationPlan } from './useMigrate';

function sameChoices(a: Record<string, string>, b: Record<string, string>): boolean {
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) => a[key] === b[key]);
}

type ColumnWarning = NonNullable<MigrationPlan['warnings']>[number];
const warningKey = (w: ColumnWarning) => columnKey(w.table, w.column);

/**
 * «Tipos elegibles» del plan (util_bbdd 9.1.0, `column_overrides`): las columnas con aviso `TYPE_CHOICE_AVAILABLE`, un
 * selector con sus alternativas y «Replanificar», que lanza otro `migrate_plan` con los mismos parámetros y los tipos
 * elegidos por columna. Vacío = el tipo que le toque por tipo origen (`type_overrides`) o el de por defecto.
 */
export function ColumnChoices({
  run,
  plan,
  selection,
  onSelect,
}: {
  run: RunDetail;
  plan: MigrationPlan;
  /** Tipos elegidos por columna; `null` = los del plan. Los guarda el visor: esta pestaña se desmonta al salir. */
  selection: Record<string, string> | null;
  onSelect: (selection: Record<string, string>) => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const launch = useLaunchRun(run.project_id);
  const editor = canRole(run.my_role, 'editor');
  // Catálogo del par, para mostrar la versión mínima y la conversión de cada alternativa; sin él, solo los tipos.
  const targetVersion =
    typeof run.params['target_version'] === 'string' ? run.params['target_version'] : null;
  const maxStringSize =
    typeof run.params['oracle_max_string_size'] === 'string' ? run.params['oracle_max_string_size'] : null;
  const catalog = useTypeChoices(plan.source_engine, plan.target_engine, targetVersion, maxStringSize);
  const columns = useMemo(
    () => (plan.warnings ?? []).filter((w) => w.code === 'TYPE_CHOICE_AVAILABLE' && w.column),
    [plan.warnings],
  );
  // Elecciones del plan con la clave de su columna (util_bbdd no distingue mayúsculas si no hay coincidencia exacta);
  // las que no casan con ninguna columna (p. ej. con schema) se conservan tal cual al replanificar.
  const initial = useMemo(() => {
    const byKey = new Map(columns.map((w) => [columnKey(w.table, w.column).toLowerCase(), w]));
    const matched: Record<string, string> = {};
    const kept: Record<string, string> = {};
    for (const [key, target] of Object.entries(plan.column_overrides ?? {})) {
      const warning = byKey.get(key.split('.').slice(-2).join('.').toLowerCase());
      if (warning) matched[columnKey(warning.table, warning.column)] = target;
      else kept[key] = target;
    }
    return { matched, kept };
  }, [columns, plan.column_overrides]);
  const chosen = selection ?? initial.matched;

  if (columns.length === 0) {
    return (
      <Text size="sm" c="dimmed">
        {t('migrate.columnTypes.none')}
      </Text>
    );
  }
  const choiceCell = (w: ColumnWarning) => {
    const key = warningKey(w);
    const [byDefault, ...alternatives] = w.proposals ?? [];
    const choice = choiceForProposals(catalog.data, w.proposals);
    return (
      <NativeSelect
        aria-label={t('migrate.columnTypes.choiceFor', { column: key })}
        size="xs"
        disabled={!editor}
        value={chosen[key] ?? ''}
        onChange={(event) => {
          const value = event.currentTarget.value;
          const next = Object.fromEntries(Object.entries(chosen).filter(([k]) => k !== key));
          onSelect(value ? { ...next, [key]: value } : next);
        }}
        data={[
          { value: '', label: t('migrate.columnTypes.unchosen') },
          ...(byDefault
            ? [{ value: byDefault, label: t('migrate.columnTypes.byDefault', { type: byDefault }) }]
            : []),
          ...alternatives.map((type, index) => ({
            value: type,
            label: alternativeLabel(t, type, choice?.min_version?.[index], choice?.value_adapters?.[index]),
          })),
        ]}
      />
    );
  };
  // Las elecciones (`chosen`) no viven en la tabla: pasar de página o buscar no las pierde.
  const tableColumns: Column<ColumnWarning>[] = [
    {
      key: 'column',
      header: t('migrate.column'),
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: warningKey,
      cell: warningKey,
    },
    {
      key: 'source',
      header: t('migrate.sourceType'),
      sortable: true,
      searchable: true,
      value: (w) => w.source_type,
      cell: (w) => w.source_type,
    },
    {
      key: 'target',
      header: t('migrate.columnTypes.planType'),
      sortable: true,
      value: (w) => w.target_type,
      cell: (w) => w.target_type,
    },
    { key: 'choice', header: t('migrate.columnTypes.choice'), cell: choiceCell },
  ];
  const changed = !sameChoices(chosen, initial.matched);
  const replan = () => {
    const overrides = formatOverrides({ ...initial.kept, ...chosen });
    launch.mutate(
      { operation: 'migrate_plan', params: { ...run.params, column_overrides: overrides || null } },
      { onSuccess: (next) => void navigate(`/runs/${next.id}`) },
    );
  };

  return (
    <Stack gap="sm">
      <Text size="sm">{t('migrate.columnTypes.intro', { count: columns.length })}</Text>
      <DataTable
        mode="client"
        rows={columns}
        rowKey={warningKey}
        columns={tableColumns}
        label={t('migrate.columnTypes.title')}
        searchLabel={t('migrate.columnTypes.search')}
        empty={t('table.noMatches')}
      />
      {editor ? (
        <Group>
          <Button onClick={replan} disabled={!changed} loading={launch.isPending}>
            {t('migrate.columnTypes.replan')}
          </Button>
          <Text size="sm" c="dimmed">
            {t('migrate.columnTypes.replanHint')}
          </Text>
        </Group>
      ) : (
        <Alert variant="light" color="gray">
          {t('migrate.columnTypes.readOnly')}
        </Alert>
      )}
      {launch.isError && <ErrorAlert error={launch.error} />}
    </Stack>
  );
}
