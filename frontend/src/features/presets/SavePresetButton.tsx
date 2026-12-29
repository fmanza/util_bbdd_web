import { Anchor, Button, Group, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Modal } from '../../components/Modal';
import { useCreatePreset } from './usePresets';

/** «Guardar ejecución» en el detalle (editores; solo operaciones con formulario, D-3): copia operación y parámetros. */
export function SavePresetButton({ projectId, runId }: { projectId: number; runId: string }) {
  const { t } = useTranslation();
  const create = useCreatePreset(projectId);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [saved, setSaved] = useState<string | null>(null);
  const close = () => {
    setOpen(false);
    setName('');
    create.reset();
  };
  return (
    <>
      <Button variant="default" onClick={() => setOpen(true)}>
        {t('presets.save')}
      </Button>
      {saved && (
        <Text size="sm" role="status">
          {t('presets.savedAs', { name: saved })}{' '}
          <Anchor component={Link} to={`/projects/${projectId}?tab=presets`} underline="always">
            {t('presets.viewAll')}
          </Anchor>
        </Text>
      )}
      <Modal opened={open} onClose={close} title={t('presets.saveTitle')}>
        <Stack>
          <Text size="sm" c="dimmed">
            {t('presets.saveIntro')}
          </Text>
          {create.isError && <ErrorAlert error={create.error} />}
          <TextInput
            label={t('presets.name')}
            value={name}
            maxLength={100}
            onChange={(event) => setName(event.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button
              disabled={!name.trim()}
              loading={create.isPending}
              onClick={() =>
                create.mutate(
                  { name: name.trim(), from_run: runId },
                  {
                    onSuccess: (preset) => {
                      setSaved(preset.name);
                      close();
                    },
                  },
                )
              }
            >
              {t('common.save')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
