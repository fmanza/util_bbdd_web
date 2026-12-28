import { Button, NumberInput, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { PendingNumber } from './pendingNumber';
import { guardFocus } from '../../components/focus';

/** Ajuste administrable tal como lo devuelve la API: valor aplicado, el de su variable `UBW_*` y si se cambió. */
export interface SettingValue {
  value: number;
  default: number;
  overridden: boolean;
}

/** Rango y presentación de un ajuste numérico (el rango es el mismo que valida la API). */
export interface SettingSpec<K extends string> {
  key: K;
  env: string;
  min: number;
  max: number;
  suffix?: string;
}

interface Props {
  label: string;
  help: string;
  env: string;
  setting: SettingValue;
  /** Cambio pendiente: `undefined` sin cambio, `null` para volver a la variable, texto si el campo está vacío. */
  pending: PendingNumber | undefined;
  min: number;
  max: number;
  suffix?: string | undefined;
  onChange: (next: PendingNumber) => void;
}

/** Campo numérico de un ajuste administrable (ADR-018): pista con el valor de su variable y «Restablecer». */
export function SettingNumberField({
  label,
  help,
  env,
  setting,
  pending,
  min,
  max,
  suffix,
  onChange,
}: Props) {
  const { t } = useTranslation();
  const value = pending === undefined ? setting.value : (pending ?? setting.default);
  return (
    <Stack gap={2}>
      <NumberInput
        label={label}
        description={`${help} ${t('adminSettings.defaultHint', { value: setting.default, env })}`}
        min={min}
        max={max}
        {...(suffix ? { suffix } : {})}
        allowDecimal={false}
        allowNegative={false}
        thousandSeparator="."
        decimalSeparator=","
        value={value}
        onChange={onChange}
        error={typeof value === 'string' ? t('auth.required') : undefined}
      />
      {pending === null ? (
        <Text size="xs" c="dimmed">
          {t('adminSettings.willReset')}
        </Text>
      ) : setting.overridden ? (
        <Button
          size="compact-xs"
          variant="subtle"
          onClick={(event) => {
            guardFocus(
              event.currentTarget,
              event.currentTarget.parentElement?.querySelector('input') ?? null,
            );
            onChange(null);
          }}
          aria-label={t('adminSettings.resetLabel', { field: label })}
          style={{ alignSelf: 'flex-start' }}
        >
          {t('adminSettings.reset')}
        </Button>
      ) : null}
    </Stack>
  );
}
