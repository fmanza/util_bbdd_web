import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api, unwrap } from '../../api/client';
import type { components } from '../../api/schema';
import { meQueryKey, type Me } from '../auth/useAuth';

export type Notification = components['schemas']['NotificationOut'];
export type NotifyRuns = components['schemas']['Me']['notify_runs'];

const KEY = ['auth', 'notifications'] as const;
/** Cada cuánto se mira el recuento. TanStack Query no sondea con la pestaña oculta (`refetchIntervalInBackground`). */
export const POLL_MS = 30_000;

/** Sin leer. La API no lo cuenta como actividad: la campana no mantiene viva una sesión abandonada. */
export function useUnreadCount(enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, 'count'],
    queryFn: async () => unwrap(await api.GET('/api/v1/auth/me/notifications/count')).unread,
    enabled,
    refetchInterval: POLL_MS,
  });
}

/** Las últimas (solo con el panel abierto). */
export function useNotifications(enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, 'list'],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/auth/me/notifications', { params: { query: { limit: 20 } } })),
    enabled,
  });
}

export function useMarkRead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components['schemas']['NotificationsRead']) =>
      unwrap(await api.POST('/api/v1/auth/me/notifications/read', { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: KEY }),
  });
}

export function useUpdateNotifyRuns() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (notify_runs: NotifyRuns): Promise<Me> =>
      unwrap(await api.PATCH('/api/v1/auth/me/preferences', { body: { notify_runs } })),
    onSuccess: (me) => queryClient.setQueryData(meQueryKey, me),
  });
}
