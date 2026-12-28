import { Alert, Button, Checkbox, Group, Radio, Stack, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { Modal } from '../../../components/Modal';

/** Qué se hace si falla una sentencia (3.15.0); la primera es la que sale elegida. */
const ON_ERROR = ['undo', 'continue', 'stop'] as const;
export type OnError = (typeof ON_ERROR)[number];

export interface ApplyChoices {
  onError: OnError;
  skipMissing: boolean;
}

interface ConfirmApplyProps {
  /** Texto que hay que escribir: el alias o `alias/base` (lo da el informe del modo seco). */
  confirmText: string;
  /** Claves del plan hacia tablas que el destino no tiene (del modo seco). */
  missing: number;
  opened: boolean;
  pending: boolean;
  error: unknown;
  onClose: () => void;
  onConfirm: (choices: ApplyChoices) => void;
}

/** Confirmación de una aplicación (ADR-008): qué hacer si algo falla, casilla y destino escrito a mano. */
export function ConfirmApply({ opened, ...form }: ConfirmApplyProps) {
  const { t } = useTranslation();
  return (
    <Modal opened={opened} onClose={form.onClose} title={t('migrate.apply.confirmTitle')} size="lg">
      <ConfirmApplyForm {...form} />
    </Modal>
  );
}

/** Dentro del `Modal`: se desmonta al cerrarlo y no conserva lo escrito ni lo elegido. */
function ConfirmApplyForm({
  confirmText,
  missing,
  pending,
  error,
  onClose,
  onConfirm,
}: Omit<ConfirmApplyProps, 'opened'>) {
  const { t } = useTranslation();
  const [understood, setUnderstood] = useState(false);
  const [typed, setTyped] = useState('');
  const [onError, setOnError] = useState<OnError>('undo');
  const [skipMissing, setSkipMissing] = useState(true);
  return (
    <Stack>
      {error !== null && <ErrorAlert error={error} />}
      <Alert color="red" title={t('migrate.apply.notAtomicTitle')}>
        {t('migrate.apply.notAtomic', { alias: confirmText })}
      </Alert>
      <Radio.Group
        label={t('migrate.apply.onError')}
        value={onError}
        onChange={(value) => setOnError(value as OnError)}
      >
        <Stack gap="xs" mt="xs">
          {ON_ERROR.map((option) => (
            <Radio
              key={option}
              value={option}
              label={t(`migrate.apply.onErrorOptions.${option}.label`)}
              description={t(`migrate.apply.onErrorOptions.${option}.hint`)}
            />
          ))}
        </Stack>
      </Radio.Group>
      {missing > 0 && (
        <Checkbox
          label={t('migrate.apply.skipMissing', { count: missing })}
          description={t('migrate.apply.skipMissingHint')}
          checked={skipMissing}
          onChange={(event) => setSkipMissing(event.currentTarget.checked)}
        />
      )}
      <Checkbox
        label={t('migrate.apply.understand')}
        checked={understood}
        onChange={(event) => setUnderstood(event.currentTarget.checked)}
      />
      <TextInput
        label={t('migrate.apply.typeAlias', { alias: confirmText })}
        value={typed}
        onChange={(event) => setTyped(event.currentTarget.value)}
        autoComplete="off"
      />
      <Group justify="flex-end">
        <Button variant="default" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button
          color="red"
          disabled={!understood || typed !== confirmText}
          loading={pending}
          onClick={() => onConfirm({ onError, skipMissing: missing > 0 && skipMissing })}
        >
          {t('migrate.apply.submit')}
        </Button>
      </Group>
    </Stack>
  );
}
