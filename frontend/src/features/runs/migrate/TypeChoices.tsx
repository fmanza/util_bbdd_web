import { Alert, Loader, NativeSelect, SimpleGrid, Text } from '@mantine/core';
import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { useTypeChoices } from '../../engines/useEngines';
import { alternativeLabel, formatOverrides, parseOverrides } from './typeOverrides';

interface Props {
  /** Motor de la conexión origen (`db_type`). */
  sourceEngine: string | undefined;
  /** Motor destino elegido (`target_engine`). */
  targetEngine: string | undefined;
  /** Versión del destino (`target_version`, util_bbdd 9.1.0): quita las alternativas que esa versión no tiene. */
  targetVersion?: string | undefined;
  value: string | null | undefined;
  onChange: (value: string | null) => void;
}

/**
 * «Tipos de datos» del plan de migración (2.8.0, util_bbdd 6.0.0 `type_overrides`): un selector por cada tipo origen
 * que tiene alternativas en el par de motores; vacío = el tipo por defecto. La elección es por tipo, para todas las
 * columnas de ese tipo.
 */
export function TypeChoices({ sourceEngine, targetEngine, targetVersion, value, onChange }: Props) {
  const { t } = useTranslation();
  const choices = useTypeChoices(sourceEngine, targetEngine, targetVersion);
  const overrides = parseOverrides(value);

  // Al cambiar el par de motores, se quitan las elecciones que ya no son válidas (el plan fallaría con ellas).
  useEffect(() => {
    if (!choices.data) return;
    const current = parseOverrides(value);
    const valid = Object.fromEntries(
      Object.entries(current).filter(([source, target]) => {
        const choice = choices.data.find((c) => c.source_type === source);
        return choice !== undefined && [choice.default, ...choice.alternatives].includes(target);
      }),
    );
    if (Object.keys(valid).length !== Object.keys(current).length) {
      onChange(Object.keys(valid).length ? formatOverrides(valid) : null);
    }
  }, [choices.data, value, onChange]);

  if (!sourceEngine || !targetEngine) {
    return (
      <Text size="sm" c="dimmed">
        {t('runs.types.choosePair')}
      </Text>
    );
  }
  if (choices.isLoading) return <Loader size="sm" aria-label={t('runs.types.loading')} />;
  if (choices.isError) return <ErrorAlert error={choices.error} />;
  if (!choices.data?.length) {
    return (
      <Alert variant="light" color="gray">
        {t('runs.types.none')}
      </Alert>
    );
  }

  const change = (source: string, target: string | null) => {
    const next = Object.fromEntries(
      Object.entries({ ...overrides, [source]: target ?? '' }).filter(([, v]) => v),
    );
    onChange(Object.keys(next).length ? formatOverrides(next) : null);
  };

  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
      {choices.data.map((choice) => (
        <NativeSelect
          key={choice.source_type}
          label={choice.source_type}
          description={t(`runs.types.reason.${choice.code}`, { defaultValue: choice.reason })}
          value={overrides[choice.source_type] ?? ''}
          onChange={(event) => change(choice.source_type, event.currentTarget.value || null)}
          data={[
            { value: '', label: t('runs.types.default', { type: choice.default }) },
            ...choice.alternatives
              .map((type, index) => ({
                type,
                since: choice.min_version?.[index] ?? null,
                adapter: choice.value_adapters?.[index] ?? null,
              }))
              .filter(({ type }) => type !== choice.default)
              .map(({ type, since, adapter }) => ({
                value: type,
                // Sin versión del destino, la mínima de la alternativa; y la conversión de valores (util_bbdd 9.1.0).
                label: alternativeLabel(t, type, since, adapter),
              })),
          ]}
        />
      ))}
    </SimpleGrid>
  );
}
