import { Alert, Button, Group, NativeSelect, Stack, Table, Text, TextInput } from '@mantine/core';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { useTypeChoices } from '../../engines/useEngines';
import { canRole } from '../../projects/useProjects';
import { type RunDetail, useLaunchRun } from '../useRuns';
import { alternativeLabel, choiceForProposals, columnKey, formatOverrides } from './typeOverrides';
import type { MigrationPlan } from './useMigrate';

function sameChoices(a: Record<string, string>, b: Record<string, string>): boolean {
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) => a[key] === b[key]);
}

/** Filas que se pintan a la vez: con más, se filtra (un schema grande puede tener miles de columnas elegibles). */
const SHOWN = 100;

/**
 * «Tipos elegibles» del plan (util_bbdd 9.1.0, `column_overrides`): las columnas con aviso `TYPE_CHOICE_AVAILABLE`, un
 * selector con sus alternativas y «Replanificar», que lanza otro `migrate_plan` con los mismos parámetros y los tipos
 * elegidos por columna. Vacío = el tipo que le toque por tipo origen (`type_overrides`) o el de por defecto.
 */
export function ColumnChoices({ run, plan }: { run: RunDetail; plan: MigrationPlan }) {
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
  const [chosen, setChosen] = useState<Record<string, string>>(initial.matched);
  const [query, setQuery] = useState('');

  if (columns.length === 0) {
    return (
      <Text size="sm" c="dimmed">
        {t('migrate.columnTypes.none')}
      </Text>
    );
  }
  const needle = query.trim().toLowerCase();
  const filtered = needle
    ? columns.filter((w) =>
        `${columnKey(w.table, w.column)} ${w.source_type ?? ''}`.toLowerCase().includes(needle),
      )
    : columns;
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
      <TextInput
        label={t('migrate.columnTypes.search')}
        value={query}
        onChange={(event) => setQuery(event.currentTarget.value)}
        maw={360}
      />
      <Table withTableBorder striped aria-label={t('migrate.columnTypes.title')}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('migrate.column')}</Table.Th>
            <Table.Th>{t('migrate.sourceType')}</Table.Th>
            <Table.Th>{t('migrate.columnTypes.planType')}</Table.Th>
            <Table.Th>{t('migrate.columnTypes.choice')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {filtered.slice(0, SHOWN).map((w) => {
            const key = columnKey(w.table, w.column);
            const [byDefault, ...alternatives] = w.proposals ?? [];
            const choice = choiceForProposals(catalog.data, w.proposals);
            return (
              <Table.Tr key={key}>
                <Table.Td>{key}</Table.Td>
                <Table.Td>{w.source_type}</Table.Td>
                <Table.Td>{w.target_type}</Table.Td>
                <Table.Td>
                  <NativeSelect
                    aria-label={t('migrate.columnTypes.choiceFor', { column: key })}
                    size="xs"
                    disabled={!editor}
                    value={chosen[key] ?? ''}
                    onChange={(event) => {
                      const value = event.currentTarget.value;
                      setChosen((current) => {
                        const next = Object.fromEntries(Object.entries(current).filter(([k]) => k !== key));
                        return value ? { ...next, [key]: value } : next;
                      });
                    }}
                    data={[
                      { value: '', label: t('migrate.columnTypes.unchosen') },
                      ...(byDefault
                        ? [
                            {
                              value: byDefault,
                              label: t('migrate.columnTypes.byDefault', { type: byDefault }),
                            },
                          ]
                        : []),
                      ...alternatives.map((type, index) => ({
                        value: type,
                        label: alternativeLabel(
                          t,
                          type,
                          choice?.min_version?.[index],
                          choice?.value_adapters?.[index],
                        ),
                      })),
                    ]}
                  />
                </Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
      {filtered.length > SHOWN && (
        <Text size="sm" c="dimmed">
          {t('migrate.columnTypes.more', { count: filtered.length - SHOWN })}
        </Text>
      )}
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
