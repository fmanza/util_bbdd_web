import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, ensureOk, unwrap } from '../../api/client';
import type { components } from '../../api/schema';
import { listQuery, type ListState } from '../../components/useListState';

export type ApiToken = components['schemas']['TokenOut'];
export type AdminToken = components['schemas']['AdminTokenOut'];
export type TokenScope = ApiToken['scopes'][number];

export const SCOPES: readonly TokenScope[] = ['runs:read', 'runs:launch'];

const mineKey = ['auth', 'tokens'] as const;
const allKey = ['admin', 'tokens'] as const;

/** Tokens de API propios (M4), sin su secreto. */
export function useMyTokens() {
  return useQuery({
    queryKey: mineKey,
    queryFn: async () => unwrap(await api.GET('/api/v1/auth/me/tokens')),
  });
}

/** Crea un token. `gcTime: 0`: el secreto de la respuesta no se queda en la caché al cerrar el diálogo. */
export function useCreateToken() {
  const queryClient = useQueryClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async (body: components['schemas']['TokenCreate']) =>
      unwrap(await api.POST('/api/v1/auth/me/tokens', { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: mineKey }),
  });
}

export function useRevokeMyToken() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      ensureOk(await api.DELETE('/api/v1/auth/me/tokens/{token_id}', { params: { path: { token_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: mineKey }),
  });
}

/** Tokens de todos los usuarios (permiso `sessions.manage`). */
export function useAllTokens(list: ListState) {
  return useQuery({
    queryKey: [...allKey, list],
    queryFn: async () => {
      const { q, limit, offset } = listQuery(list);
      return unwrap(await api.GET('/api/v1/admin/tokens', { params: { query: { q, limit, offset } } }));
    },
    placeholderData: keepPreviousData,
  });
}

export function useRevokeAnyToken() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      ensureOk(await api.DELETE('/api/v1/admin/tokens/{token_id}', { params: { path: { token_id: id } } })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: allKey });
      await queryClient.invalidateQueries({ queryKey: mineKey });
    },
  });
}
