import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, unwrap } from '../../api/client';
import type { components } from '../../api/schema';

export type RunLimits = components['schemas']['RunLimitsOut'];
export type RunLimitsUpdate = components['schemas']['RunLimitsUpdate'];
export type OperationLimit = components['schemas']['OperationLimitOut'];

const limitsKey = ['admin', 'run-limits'] as const;

/** Límites de tiempo de las ejecuciones (ADR-017): generales y por operación. */
export function useRunLimits() {
  return useQuery({
    queryKey: limitsKey,
    queryFn: async () => unwrap(await api.GET('/api/v1/admin/run-limits')),
  });
}

/** Guarda los límites (`null` = volver al valor por defecto); el catálogo de operaciones los muestra al lanzar. */
export function useUpdateRunLimits() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: RunLimitsUpdate) =>
      unwrap(await api.PATCH('/api/v1/admin/run-limits', { body })),
    onSuccess: (data) => {
      queryClient.setQueryData(limitsKey, data);
      return queryClient.invalidateQueries({ queryKey: ['operations'] });
    },
  });
}
