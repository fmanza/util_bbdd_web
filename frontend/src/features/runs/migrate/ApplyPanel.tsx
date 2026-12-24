import { Anchor, Button, Group, NativeSelect, Stack, Table, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { ScrollTable } from '../../../components/ScrollTable';
import { formatDateTime } from '../../../components/format';
import { can, useMe } from '../../auth/useAuth';
import { useProjectConnections } from '../../projects/useProjects';
import { RunStatusBadge } from '../RunStatusBadge';
import { type RunDetail, useLaunchRun } from '../useRuns';
import { type ApplyChoices, ConfirmApply } from './ConfirmApply';
import { DATABASE_ENGINES, type PlanText } from './databaseText';
import { TargetDatabase } from './TargetDatabase';
import { type MigrationPlan, usableDryRun, useMigrationReport, usePlanApplications } from './useMigrate';

/** Conexión y, si no es la suya, base de una aplicación o un modo seco. */
function targetName(run: Pick<RunDetail, 'params'>): string {
  const database = run.params['target_database'];
  const alias = String(run.params['target_connection']);
  return typeof database === 'string' && database ? `${alias}/${database}` : alias;
}

const text = (value: unknown) => (typeof value === 'string' && value ? value : null);

/** Charset y collation que el plan fija para las tablas del destino (parámetros con los que se generó). */
function planText(params: RunDetail['params']): PlanText {
  return {
    charset: text(params['charset']),
    collation: text(params['collation'] ?? params['sql_server_collation'] ?? params['pg_collation']),
  };
}

/**
 * Aplicar un plan en una conexión destino (ADR-008): permiso `ddl.apply` + owner, destino no `read_only` del motor
 * del plan, modo seco previo (menos de 60 min) y doble confirmación. La API vuelve a comprobarlo todo.
 */
export function ApplyPanel({ run, plan }: { run: RunDetail; plan: MigrationPlan }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const connections = useProjectConnections(run.project_id);
  const applications = usePlanApplications(run.project_id, run.id);
  const launch = useLaunchRun(run.project_id);
  const [target, setTarget] = useState('');
  const [database, setDatabase] = useState('');
  const [confirming, setConfirming] = useState(false);

  const allowed = can(me, 'ddl.apply') && run.my_role === 'owner';
  const blocked = plan.error_count > 0 || Boolean(plan.fk_blocking);
  const eligible = (connections.data ?? []).filter((c) => c.db_type === plan.target_engine && !c.read_only);
  // Referencia de «ahora»: la última consulta del historial (se refresca sola; la API comprueba la hora real).
  const now = applications.dataUpdatedAt;
  const dryRun = (applications.data ?? []).find((a) => target && usableDryRun(a, target, database, now));
  // El informe del modo seco dice qué texto confirma ese destino y qué claves apuntan a tablas que no están.
  const report = useMigrationReport(dryRun?.id ?? '', dryRun !== undefined);
  const confirmText = report.data?.confirm_text ?? (database ? `${target}/${database}` : target);

  const submit = (mode: 'dry_run' | 'apply', choices?: ApplyChoices) =>
    launch.mutate(
      {
        operation: 'migrate_apply',
        params: {
          plan_run: run.id,
          target_connection: target,
          mode,
          ...(database ? { target_database: database } : {}),
          ...(choices
            ? {
                dry_run_run: dryRun?.id ?? null,
                confirm: confirmText,
                on_error: choices.onError,
                skip_missing_references: choices.skipMissing,
              }
            : {}),
        },
      },
      { onSuccess: (created) => void navigate(`/runs/${created.id}`) },
    );

  return (
    <Stack>
      <Title order={4}>{t('migrate.apply.title')}</Title>
      {!allowed ? (
        <Text size="sm" c="dimmed">
          {can(me, 'ddl.apply') ? t('migrate.apply.ownerOnly') : t('migrate.apply.noPermission')}
        </Text>
      ) : blocked ? (
        <Text size="sm" c="dimmed">
          {t('migrate.apply.planBlocked')}
        </Text>
      ) : eligible.length === 0 ? (
        <Text size="sm" c="dimmed">
          {t('migrate.apply.noTargets', { engine: plan.target_engine })}
        </Text>
      ) : (
        <Stack>
          {launch.isError && !confirming && <ErrorAlert error={launch.error} />}
          <NativeSelect
            label={t('migrate.apply.target')}
            value={target}
            onChange={(event) => {
              setTarget(event.currentTarget.value);
              setDatabase('');
            }}
            data={[
              { value: '', label: t('migrate.apply.chooseTarget') },
              ...eligible.map((c) => ({ value: c.alias, label: `${c.alias} · ${c.connection_name}` })),
            ]}
          />
          {target && DATABASE_ENGINES.includes(plan.target_engine) && (
            <TargetDatabase
              key={target}
              projectId={run.project_id}
              alias={target}
              engine={plan.target_engine}
              value={database}
              onChange={setDatabase}
              planText={planText(run.params)}
            />
          )}
          <Text size="sm" c="dimmed">
            {t('migrate.apply.steps')}
          </Text>
          <Group>
            <Button
              variant="light"
              disabled={!target}
              loading={launch.isPending}
              onClick={() => submit('dry_run')}
            >
              {t('migrate.apply.dryRun')}
            </Button>
            <Button color="red" disabled={!dryRun || report.isPending} onClick={() => setConfirming(true)}>
              {t('migrate.apply.open')}
            </Button>
          </Group>
          {target && !dryRun && (
            <Text size="xs" c="dimmed">
              {t('migrate.apply.needsDryRun')}
            </Text>
          )}
          <ConfirmApply
            key={dryRun?.id ?? 'none'}
            confirmText={confirmText}
            missing={report.data?.missing_references.length ?? 0}
            opened={confirming}
            pending={launch.isPending}
            error={confirming && launch.isError ? launch.error : null}
            onClose={() => {
              setConfirming(false);
              launch.reset();
            }}
            onConfirm={(choices) => submit('apply', choices)}
          />
        </Stack>
      )}
      {(applications.data ?? []).length > 0 && (
        <ScrollTable striped withTableBorder label={t('migrate.apply.history')}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('migrate.apply.mode')}</Table.Th>
              <Table.Th>{t('migrate.apply.target')}</Table.Th>
              <Table.Th>{t('runs.createdAt')}</Table.Th>
              <Table.Th>{t('runs.statusLabel')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(applications.data ?? []).map((a) => (
              <Table.Tr key={a.id}>
                <Table.Td>
                  <Anchor component={Link} to={`/runs/${a.id}`}>
                    {t(`migrate.apply.modes.${String(a.params['mode'])}`)}
                  </Anchor>
                </Table.Td>
                <Table.Td>{targetName(a)}</Table.Td>
                <Table.Td>{formatDateTime(a.created_at)}</Table.Td>
                <Table.Td>
                  <RunStatusBadge status={a.status} />
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </ScrollTable>
      )}
    </Stack>
  );
}
