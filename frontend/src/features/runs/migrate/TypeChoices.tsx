import { Alert, NativeSelect, SimpleGrid, Text } from '@mantine/core';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { guardFocus } from '../../../components/focus';
import { Loading } from '../../../components/Loading';
import { type TypeChoice, useTypeChoices } from '../../engines/useEngines';
import { alternativeLabel, formatOverrides, parseOverrides } from './typeOverrides';

interface Props {
  /** Motor de la conexión origen (`db_type`). */
  sourceEngine: string | undefined;
  /** Motor destino elegido (`target_engine`). */
  targetEngine: string | undefined;
  /** Versión del destino (`target_version`, util_bbdd 9.1.0): quita las alternativas que esa versión no tiene. */
  targetVersion?: string | undefined;
  /** `MAX_STRING_SIZE` de Oracle destino (util_bbdd 9.2.0): con `4000` no se ofrece `VARCHAR2(32767 CHAR)`. */
  oracleMaxStringSize?: string | undefined;
  value: string | null | undefined;
  onChange: (value: string | null) => void;
}

/** Elecciones de `overrides` que el catálogo `data` ya no admite; sin catálogo, ninguna. */
function invalidChoices(
  overrides: Record<string, string>,
  data: TypeChoice[] | undefined,
): [string, string][] {
  if (!data) return [];
  return Object.entries(overrides).filter(([source, target]) => {
    const choice = data.find((c) => c.source_type === source);
    return choice === undefined || ![choice.default, ...choice.alternatives].includes(target);
  });
}

/**
 * «Tipos de datos» del plan de migración (2.8.0, util_bbdd 6.0.0 `type_overrides`): un selector por cada tipo origen
 * que tiene alternativas en el par de motores; vacío = el tipo por defecto. La elección es por tipo, para todas las
 * columnas de ese tipo.
 */
export function TypeChoices({
  sourceEngine,
  targetEngine,
  targetVersion,
  oracleMaxStringSize,
  value,
  onChange,
}: Props) {
  const { t } = useTranslation();
  const choices = useTypeChoices(sourceEngine, targetEngine, targetVersion, oracleMaxStringSize);
  const overrides = parseOverrides(value);
  // Elecciones quitadas en el último cambio de motores, versión o MAX_STRING_SIZE: se avisa (antes se quitaban en
  // silencio y el plan salía con el tipo por defecto sin que se notara). Se calcula al llegar un catálogo nuevo,
  // durante el render (patrón de React para derivar estado de un cambio de datos), no en el efecto.
  const [removed, setRemoved] = useState<string[]>([]);
  const [seen, setSeen] = useState(choices.data);
  if (choices.data !== seen) {
    setSeen(choices.data);
    const dropped = invalidChoices(overrides, choices.data);
    if (dropped.length) setRemoved(dropped.map(([source, target]) => `${source} → ${target}`));
  }

  // Al cambiar el par de motores, se quitan las elecciones que ya no son válidas (el plan fallaría con ellas).
  useEffect(() => {
    if (!choices.data) return;
    const current = parseOverrides(value);
    const dropped = new Set(invalidChoices(current, choices.data).map(([source]) => source));
    if (dropped.size) {
      const valid = Object.fromEntries(Object.entries(current).filter(([source]) => !dropped.has(source)));
      onChange(Object.keys(valid).length ? formatOverrides(valid) : null);
    }
  }, [choices.data, value, onChange]);

  const notice = removed.length > 0 && (
    <Alert
      variant="light"
      color="yellow"
      withCloseButton
      closeButtonLabel={t('runs.types.removedClose')}
      onClose={() => {
        guardFocus();
        setRemoved([]);
      }}
      mb="sm"
    >
      {t('runs.types.removed', { count: removed.length, list: removed.join(', ') })}
    </Alert>
  );

  if (!sourceEngine || !targetEngine) {
    return (
      <Text size="sm" c="dimmed">
        {t('runs.types.choosePair')}
      </Text>
    );
  }
  if (choices.isLoading) return <Loading size="sm" label={t('runs.types.loading')} />;
  if (choices.isError) return <ErrorAlert error={choices.error} />;
  if (!choices.data?.length) {
    return (
      <>
        {notice}
        <Alert variant="light" color="gray">
          {t('runs.types.none')}
        </Alert>
      </>
    );
  }

  const change = (source: string, target: string | null) => {
    const next = Object.fromEntries(
      Object.entries({ ...overrides, [source]: target ?? '' }).filter(([, v]) => v),
    );
    onChange(Object.keys(next).length ? formatOverrides(next) : null);
  };

  return (
    <>
      {notice}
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
    </>
  );
}
