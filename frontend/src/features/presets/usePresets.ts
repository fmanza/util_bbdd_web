import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, ensureOk, unwrap } from '../../api/client';
import type { components } from '../../api/schema';

export type Preset = components['schemas']['PresetOut'];
export type PresetCreate = components['schemas']['PresetCreate'];

const presetsKey = (projectId: number) => ['projects', projectId, 'presets'] as const;

/** Ejecuciones guardadas del proyecto (M2), con su validez. */
export function usePresets(projectId: number) {
  return useQuery({
    queryKey: presetsKey(projectId),
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/projects/{project_id}/presets', {
          params: { path: { project_id: projectId } },
        }),
      ),
  });
}

/** Guarda una ejecución: con `operation` + `params` o copiando los de `from_run`. */
export function useCreatePreset(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: PresetCreate) =>
      unwrap(
        await api.POST('/api/v1/projects/{project_id}/presets', {
          params: { path: { project_id: projectId } },
          body,
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: presetsKey(projectId) }),
  });
}

export function useRenamePreset(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, name }: { id: number; name: string }) =>
      unwrap(
        await api.PATCH('/api/v1/projects/{project_id}/presets/{preset_id}', {
          params: { path: { project_id: projectId, preset_id: id } },
          body: { name },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: presetsKey(projectId) }),
  });
}

export function useDeletePreset(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      ensureOk(
        await api.DELETE('/api/v1/projects/{project_id}/presets/{preset_id}', {
          params: { path: { project_id: projectId, preset_id: id } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: presetsKey(projectId) }),
  });
}

/** Lanza una ejecución guardada; devuelve la ejecución encolada. */
export function useLaunchPreset(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      unwrap(
        await api.POST('/api/v1/projects/{project_id}/presets/{preset_id}/runs', {
          params: { path: { project_id: projectId, preset_id: id } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['projects'] }),
  });
}
