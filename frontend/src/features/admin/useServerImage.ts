import { useQuery } from '@tanstack/react-query';

import { api, unwrap } from '../../api/client';
import type { components } from '../../api/schema';

export type ServerImage = components['schemas']['ServerImageOut'];
export type ImageVariant = components['schemas']['ImageVariantOut'];

/** Variantes opcionales de la imagen del servidor y las piezas que tiene cada una. */
export function useServerImage() {
  return useQuery({
    queryKey: ['admin', 'server-image'],
    queryFn: async () => unwrap(await api.GET('/api/v1/admin/server-image')),
  });
}
