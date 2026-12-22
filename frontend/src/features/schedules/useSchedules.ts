import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, ensureOk, unwrap } from '../../api/client';
import type { components } from '../../api/schema';

export type Schedule = components['schemas']['ScheduleOut'];
export type ScheduleSpec = components['schemas']['ScheduleSpec'];
export type ScheduleKind = ScheduleSpec['kind'];

const schedulesKey = (projectId: number) => ['projects', projectId, 'schedules'] as const;

/** Programaciones del proyecto (M3), con su próximo lanzamiento y el resultado del último. */
export function useSchedules(projectId: number) {
  return useQuery({
    queryKey: schedulesKey(projectId),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/projects/{project_id}/schedules', {
          params: { path: { project_id: projectId } },
        }),
      ),
  });
}

/** Crea la programación de una ejecución guardada o, con `id`, cambia la que tiene. */
export function useSaveSchedule(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      presetId,
      spec,
      enabled,
    }: {
      id: number | null;
      presetId: number;
      spec: ScheduleSpec;
      enabled: boolean;
    }) =>
      id === null
        ? unwrap(
            await api.POST('/api/v1/projects/{project_id}/schedules', {
              params: { path: { project_id: projectId } },
              body: { preset_id: presetId, spec, enabled },
            }),
          )
        : unwrap(
            await api.PATCH('/api/v1/projects/{project_id}/schedules/{schedule_id}', {
              params: { path: { project_id: projectId, schedule_id: id } },
              body: { spec, enabled },
            }),
          ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: schedulesKey(projectId) }),
  });
}

export function useDeleteSchedule(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      ensureOk(
        await api.DELETE('/api/v1/projects/{project_id}/schedules/{schedule_id}', {
          params: { path: { project_id: projectId, schedule_id: id } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: schedulesKey(projectId) }),
  });
}
