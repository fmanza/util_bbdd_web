import { Badge, Button, Group, Loader, Modal, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { DataTable } from '../../components/DataTable';
import { ErrorAlert } from '../../components/ErrorAlert';
import { formatDateTime } from '../../components/format';
import type { Column } from '../../components/tableState';
import { canRole, type Project } from '../projects/useProjects';
import { useOperations } from '../runs/useRuns';
import { type Preset, useDeletePreset, useLaunchPreset, usePresets, useRenamePreset } from './usePresets';

const NAME_MAX = 100;

function RenameModal({
  projectId,
  preset,
  onClose,
}: {
  projectId: number;
  preset: Preset;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const rename = useRenamePreset(projectId);
  const [name, setName] = useState(preset.name);
  return (
    <Modal opened onClose={onClose} title={t('presets.renameTitle')}>
      <Stack>
        {rename.isError && <ErrorAlert error={rename.error} />}
        <TextInput
          label={t('presets.name')}
          value={name}
          maxLength={NAME_MAX}
          onChange={(event) => setName(event.currentTarget.value)}
          data-autofocus
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button
            disabled={!name.trim() || name.trim() === preset.name}
            loading={rename.isPending}
            onClick={() => rename.mutate({ id: preset.id, name: name.trim() }, { onSuccess: onClose })}
          >
            {t('common.save')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** Ejecuciones guardadas del proyecto (M2): lanzar, renombrar y borrar (editores); los lectores solo las ven. */
export function PresetsTab({ project }: { project: Project }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const editor = canRole(project.my_role, 'editor');
  const presets = usePresets(project.id);
  const operations = useOperations();
  const launch = useLaunchPreset(project.id);
  const remove = useDeletePreset(project.id);
  const [renaming, setRenaming] = useState<Preset | null>(null);
  const [deleting, setDeleting] = useState<Preset | null>(null);
  const title = (name: string) => operations.data?.find((op) => op.name === name)?.title ?? name;

  const columns: Column<Preset>[] = [
    {
      key: 'name',
      header: t('presets.name'),
      rowHeader: true,
      sortable: true,
      searchable: true,
      value: (preset) => preset.name,
      cell: (preset) => <Text fw={500}>{preset.name}</Text>,
    },
    {
      key: 'operation',
      header: t('presets.operation'),
      sortable: true,
      searchable: true,
      value: (preset) => title(preset.operation),
      cell: (preset) => <Text size="sm">{title(preset.operation)}</Text>,
    },
    {
      key: 'valid',
      header: t('presets.state'),
      cell: (preset) =>
        preset.valid ? (
          <Badge variant="light" color="green">
            {t('presets.valid')}
          </Badge>
        ) : (
          <Stack gap={2}>
            <Badge variant="light" color="orange">
              {t('presets.invalid')}
            </Badge>
            <Text size="xs" c="dimmed">
              {preset.invalid_reason}
            </Text>
          </Stack>
        ),
    },
    {
      key: 'created_at',
      header: t('presets.created'),
      sortable: true,
      nowrap: true,
      value: (preset) => preset.created_at,
      cell: (preset) => (
        <Text size="sm">
          {formatDateTime(preset.created_at)}
          {preset.created_by ? ` · ${preset.created_by}` : ''}
        </Text>
      ),
    },
  ];
  if (editor) {
    columns.push({
      key: 'actions',
      header: t('common.actions'),
      hiddenHeader: true,
      cell: (preset) => (
        <Group gap={4} wrap="nowrap">
          <Button
            size="xs"
            disabled={!preset.valid}
            loading={launch.isPending && launch.variables === preset.id}
            aria-label={t('presets.launchLabel', { name: preset.name })}
            onClick={() => launch.mutate(preset.id, { onSuccess: (run) => void navigate(`/runs/${run.id}`) })}
          >
            {t('presets.launch')}
          </Button>
          <Button
            size="xs"
            variant="light"
            aria-label={t('presets.renameLabel', { name: preset.name })}
            onClick={() => setRenaming(preset)}
          >
            {t('presets.rename')}
          </Button>
          <Button
            size="xs"
            color="red"
            variant="light"
            aria-label={t('presets.deleteLabel', { name: preset.name })}
            onClick={() => setDeleting(preset)}
          >
            {t('common.delete')}
          </Button>
        </Group>
      ),
    });
  }

  return (
    <Stack>
      <Text c="dimmed">{t('presets.intro')}</Text>
      {presets.isPending && <Loader aria-label={t('common.loading')} />}
      {presets.isError && <ErrorAlert error={presets.error} />}
      {launch.isError && <ErrorAlert error={launch.error} />}
      {remove.isError && <ErrorAlert error={remove.error} />}
      {presets.data && (
        <DataTable
          mode="client"
          label={t('presets.title')}
          searchLabel={t('presets.search')}
          empty={t('presets.empty')}
          columns={columns}
          rowKey={(preset) => preset.id}
          rows={presets.data}
          minWidth={720}
        />
      )}
      {renaming && (
        <RenameModal
          key={renaming.id}
          projectId={project.id}
          preset={renaming}
          onClose={() => setRenaming(null)}
        />
      )}
      <Modal opened={deleting !== null} onClose={() => setDeleting(null)} title={t('presets.deleteTitle')}>
        {deleting && (
          <Stack>
            <Text>{t('presets.deleteBody', { name: deleting.name })}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setDeleting(null)}>
                {t('common.cancel')}
              </Button>
              <Button
                color="red"
                loading={remove.isPending}
                onClick={() => remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
              >
                {t('common.delete')}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}
