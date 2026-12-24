import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { api, isApiError, unwrap } from '../../../api/client';
import type { components } from '../../../api/schema';
import type { RunDetail } from '../useRuns';

export type MigrationPlan = components['schemas']['MigrationPlanOut'];
export type MigrationReport = components['schemas']['MigrationReportOut'];
export type PlanWarning = components['schemas']['PlanWarningOut'];
export type FkMismatch = components['schemas']['FkMismatchOut'];
export type MissingReference = components['schemas']['MissingReferenceOut'];
export type StatementFailure = components['schemas']['StatementFailureOut'];
export type UndoReport = components['schemas']['UndoOut'];
export type DatabaseOptions = components['schemas']['DatabaseOptionsOut'];
export type CreatedDatabase = components['schemas']['DatabaseCreatedOut'];

/** Antigüedad máxima del modo seco que permite aplicar (la API lo vuelve a comprobar). */
export const DRY_RUN_MAX_AGE_MS = 60 * 60 * 1000;

/** Los avisos y motivos llegan en el idioma de la petición (ADR-015): el idioma forma parte de la clave. */
export function usePlan(runId: string, enabled: boolean) {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['runs', runId, 'plan', { lang: i18n.language }],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/runs/{run_id}/plan', { params: { path: { run_id: runId } } })),
    enabled,
    staleTime: Infinity,
  });
}

export function useMigrationReport(runId: string, enabled: boolean) {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['runs', runId, 'migration-report', { lang: i18n.language }],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/runs/{run_id}/migration-report', { params: { path: { run_id: runId } } }),
      ),
    enabled,
    staleTime: Infinity,
    retry: false,
  });
}

/** Resultado de `migrate_undo` (3.15.0): lo borrado, o lo que se borraría, y lo que se queda. */
export function useUndoReport(runId: string, enabled: boolean) {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['runs', runId, 'undo-report', { lang: i18n.language }],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/runs/{run_id}/undo-report', { params: { path: { run_id: runId } } })),
    enabled,
    staleTime: Infinity,
    retry: false,
  });
}

const databasesKey = (projectId: number, alias: string) => ['projects', projectId, 'databases', alias];

/** Bases del servidor de una conexión del proyecto donde se puede migrar. */
export function useTargetDatabases(projectId: number, alias: string) {
  return useQuery({
    queryKey: databasesKey(projectId, alias),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/projects/{project_id}/connections/{alias}/databases', {
          params: { path: { project_id: projectId, alias } },
        }),
      ),
    staleTime: 60_000,
    retry: false,
  });
}

/** Charsets y collations con los que el servidor puede crear una base, y si la conexión tiene permiso. */
export function useDatabaseOptions(projectId: number, alias: string, enabled: boolean) {
  return useQuery({
    queryKey: [...databasesKey(projectId, alias), 'options'],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/projects/{project_id}/connections/{alias}/databases/options', {
          params: { path: { project_id: projectId, alias } },
        }),
      ),
    enabled,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useCreateDatabase(projectId: number, alias: string) {
  const queryClient = useQueryClient();
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: databasesKey(projectId, alias), exact: true });
  return useMutation({
    mutationFn: async (body: components['schemas']['DatabaseCreateIn']) =>
      unwrap(
        await api.POST('/api/v1/projects/{project_id}/connections/{alias}/databases', {
          params: { path: { project_id: projectId, alias } },
          body,
        }),
      ),
    onSuccess: () => void refresh(),
    // Ya existía: que salga en la lista para poder elegirla.
    onError: (error) => {
      if (isApiError(error, 409)) void refresh();
    },
  });
}

/** Ejecuciones `migrate_apply` del proyecto para un plan (modos secos y aplicaciones), más recientes primero. */
export function usePlanApplications(projectId: number, planId: string) {
  return useQuery({
    queryKey: ['projects', projectId, 'runs', 'migrate-apply', planId],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/projects/{project_id}/runs', {
          params: {
            path: { project_id: projectId },
            query: { operation: 'migrate_apply', limit: 50, offset: 0 },
          },
        }),
      ),
    select: (page) => page.items.filter((run) => run.params['plan_run'] === planId),
    refetchInterval: (query) =>
      query.state.data?.items.some((run) => run.status === 'queued' || run.status === 'running')
        ? 3000
        : false,
  });
}

/** Un modo seco correcto, de la conexión y la base elegidas (`''` = la de la conexión) y de hace menos de una hora, permite aplicar. */
export function usableDryRun(
  run: Pick<RunDetail, 'params' | 'status' | 'finished_at'>,
  target: string,
  database: string,
  now: number,
) {
  return (
    run.status === 'succeeded' &&
    run.params['mode'] === 'dry_run' &&
    run.params['target_connection'] === target &&
    (run.params['target_database'] ?? '') === database &&
    run.finished_at !== null &&
    now - new Date(run.finished_at).getTime() < DRY_RUN_MAX_AGE_MS
  );
}
