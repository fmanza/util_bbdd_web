import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { api, unwrap } from '../../api/client';
import type { components } from '../../api/schema';

export type Engine = components['schemas']['EngineOut'];
export type EngineDetail = components['schemas']['EngineDetailOut'];
export type EngineParam = components['schemas']['ParamOut'];
export type ReadinessCheck = components['schemas']['ReadinessCheckOut'];

// El catálogo solo cambia con la versión de util_bbdd: se cachea durante la sesión. Las etiquetas y ayudas vienen en el
// idioma de la petición (ADR-015), así que el idioma forma parte de la clave.
const CATALOG_STALE_TIME = 60 * 60_000;

export function useEngines() {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['engines', { lang: i18n.language }],
    queryFn: async () => unwrap(await api.GET('/api/v1/engines')),
    staleTime: CATALOG_STALE_TIME,
  });
}

export function useEngine(dbType: string | null | undefined) {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['engines', dbType, { lang: i18n.language }],
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/engines/{db_type}', { params: { path: { db_type: dbType ?? '' } } })),
    enabled: Boolean(dbType),
    staleTime: CATALOG_STALE_TIME,
  });
}

export type TypeChoice = components['schemas']['TypeChoiceOut'];

/** Versión del motor destino que acepta la API (`10.11`, `23`, `16.0`). */
export const TARGET_VERSION = /^\d{1,4}(\.\d{1,4}){0,3}$/;

/** Valores de `oracle_max_string_size` (util_bbdd 9.1.0): `STANDARD` y `EXTENDED`. */
const MAX_STRING_SIZES = ['4000', '32767'] as const;
type MaxStringSize = (typeof MAX_STRING_SIZES)[number];

/**
 * Tipos con alternativas de tipo destino al migrar de `source` a `target` (util_bbdd 6.0.0, `type_choices`). Con una
 * `version` válida del destino (util_bbdd 9.1.0), solo las alternativas que esa versión tiene; si no, todas con su
 * versión mínima (`min_version`). Con destino Oracle y `maxStringSize` (util_bbdd 9.2.0), solo las que caben en ese
 * `MAX_STRING_SIZE`: con `4000` no se ofrece `VARCHAR2(32767 CHAR)`.
 */
export function useTypeChoices(
  source: string | null | undefined,
  target: string | null | undefined,
  version?: string | null,
  maxStringSize?: string | null,
) {
  const targetVersion = version && TARGET_VERSION.test(version) ? version : undefined;
  const size =
    target === 'oracle' &&
    (MAX_STRING_SIZES as readonly (string | null | undefined)[]).includes(maxStringSize)
      ? (maxStringSize as MaxStringSize)
      : undefined;
  return useQuery({
    queryKey: ['engines', 'type-choices', source, target, targetVersion ?? null, size ?? null],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/engines/migration/type-choices', {
          params: {
            query: {
              source: source ?? '',
              target: target ?? '',
              ...(targetVersion ? { target_version: targetVersion } : {}),
              ...(size ? { oracle_max_string_size: size } : {}),
            },
          },
        }),
      ),
    enabled: Boolean(source && target && source !== target),
    staleTime: CATALOG_STALE_TIME,
    retry: false,
  });
}

export type FallbackChoices = components['schemas']['FallbackChoicesOut'];

/** Parámetros de `migrate_plan` cuyo tipo emitido depende del motor destino (util_bbdd 9.1.0). */
export const FALLBACK_PARAMS = ['number_fallback', 'numeric_fallback'] as const;

/**
 * Tipo que emite `target` para cada valor de `number_fallback` y `numeric_fallback` (util_bbdd 9.1.0,
 * `number_fallback_choices`): con MariaDB, `NUMERIC` es `DECIMAL(65,30)`.
 */
export function useFallbackChoices(target: string | null | undefined, enabled = true) {
  return useQuery({
    queryKey: ['engines', 'fallback-choices', target],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/engines/migration/fallback-choices', {
          params: { query: { target: target ?? '' } },
        }),
      ),
    enabled: enabled && Boolean(target),
    staleTime: CATALOG_STALE_TIME,
    retry: false,
  });
}

/** Tipo emitido para `value` de `param` si difiere del valor; si no (o sin datos), `undefined`. */
export function fallbackTargetType(
  choices: FallbackChoices | undefined,
  param: string,
  value: string,
): string | undefined {
  if (!choices || !(FALLBACK_PARAMS as readonly string[]).includes(param)) return undefined;
  const found = choices[param as (typeof FALLBACK_PARAMS)[number]].find((c) => c.value === value);
  return found && found.target_type !== value ? found.target_type : undefined;
}

/** Qué revisa el readiness del motor y por qué (`readiness_catalog` de util_bbdd 8.0.0), sin conectar. */
export function useReadinessChecks(dbType: string | null | undefined) {
  const { i18n } = useTranslation();
  return useQuery({
    queryKey: ['engines', dbType, 'readiness-checks', { lang: i18n.language }],
    queryFn: async () =>
      unwrap(
        await api.GET('/api/v1/engines/{db_type}/readiness-checks', {
          params: { path: { db_type: dbType ?? '' } },
        }),
      ),
    enabled: Boolean(dbType),
    staleTime: CATALOG_STALE_TIME,
  });
}
