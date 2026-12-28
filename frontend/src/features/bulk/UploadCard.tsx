import {
  ActionIcon,
  Alert,
  Button,
  Card,
  FileInput,
  Group,
  Progress,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { InlineAction } from '../../components/InlineAction';
import { ScrollTable } from '../../components/ScrollTable';
import { guardFocus } from '../../components/focus';
import { formatBytes, formatDateTime } from '../../components/format';
import { type Project } from '../projects/useProjects';
import { useMyStorage } from '../storage/useStorage';
import { isAbort, type Upload, useDeleteUpload, useUploadFile, useUploads } from './useBulk';

function UploadsList({ project, uploads }: { project: Project; uploads: Upload[] }) {
  const { t } = useTranslation();
  const remove = useDeleteUpload(project.id);
  if (uploads.length === 0) return <Text c="dimmed">{t('bulk.uploads.empty')}</Text>;
  return (
    <Stack gap="xs">
      {remove.isError && <ErrorAlert error={remove.error} />}
      <ScrollTable striped withTableBorder label={t('bulk.uploads.title')}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('bulk.uploads.file')}</Table.Th>
            <Table.Th>{t('bulk.uploads.size')}</Table.Th>
            <Table.Th>{t('bulk.uploads.created')}</Table.Th>
            <Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {uploads.map((u) => (
            <Table.Tr key={u.id}>
              <Table.Td>{u.filename}</Table.Td>
              <Table.Td>{formatBytes(u.size_bytes)}</Table.Td>
              <Table.Td>
                {formatDateTime(u.created_at)}
                {u.username ? ` · ${u.username}` : ''}
              </Table.Td>
              <Table.Td>
                <ActionIcon
                  variant="subtle"
                  color="red"
                  aria-label={t('bulk.uploads.delete', { name: u.filename })}
                  onClick={() => {
                    guardFocus();
                    remove.mutate(u.id);
                  }}
                >
                  ×
                </ActionIcon>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </ScrollTable>
    </Stack>
  );
}

/** Subida de ficheros del proyecto y su lista; `onUploaded` recibe el fichero recién subido. */
export function UploadCard({ project, onUploaded }: { project: Project; onUploaded: (id: string) => void }) {
  const { t } = useTranslation();
  const uploads = useUploads(project.id);
  const send = useUploadFile(project.id);
  // Máximo vigente (Administración → Almacenamiento): se avisa antes de enviar un fichero que no cabe.
  const maxMb = useMyStorage().data?.upload_max_mb;
  const [file, setFile] = useState<File | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const tooBig = Boolean(file && maxMb && file.size > maxMb * 1024 * 1024);
  const uploadedPct = send.progress?.total
    ? Math.min(100, Math.round((send.progress.loaded * 100) / send.progress.total))
    : 0;

  return (
    <Card withBorder>
      <Stack>
        <Title order={3}>{t('bulk.uploads.title')}</Title>
        <Text size="sm" c="dimmed">
          {t('bulk.uploads.hint')}
        </Text>
        {send.isError && !isAbort(send.error) && <ErrorAlert error={send.error} />}
        {tooBig && (
          <Alert color="red" role="alert">
            {t('bulk.uploads.tooBig', { size: formatBytes(file?.size ?? 0), max: maxMb })}
          </Alert>
        )}
        <Group align="flex-start">
          <FileInput
            label={t('bulk.uploads.choose')}
            description={maxMb ? t('bulk.uploads.max', { max: maxMb }) : undefined}
            accept=".csv,.csv.gz,.xlsx,.parquet"
            value={file}
            onChange={(next) => {
              setFile(next);
              setSent(null);
            }}
            clearable
            disabled={send.isPending}
            w={320}
          />
          <InlineAction>
            <Group gap="sm">
              <Button
                disabled={!file || tooBig}
                loading={send.isPending}
                onClick={() =>
                  file &&
                  send.mutate(file, {
                    onSuccess: (created) => {
                      setFile(null);
                      setSent(created.filename);
                      onUploaded(created.id);
                    },
                  })
                }
              >
                {t('bulk.uploads.send')}
              </Button>
              {send.isPending && (
                <Button
                  variant="default"
                  onClick={send.cancel}
                  onFocus={(event) => guardFocus(event.currentTarget)}
                >
                  {t('bulk.uploads.cancel')}
                </Button>
              )}
            </Group>
          </InlineAction>
        </Group>
        <Stack gap={4}>
          {send.progress && (
            <Progress
              value={uploadedPct}
              animated={uploadedPct >= 100}
              aria-label={t('bulk.uploads.progressLabel')}
            />
          )}
          {/* Siempre montado, para que se anuncie también el final (WCAG 4.1.3). */}
          <Text size="xs" c="dimmed" role="status">
            {!send.progress
              ? sent && t('bulk.uploads.sent', { name: sent })
              : uploadedPct >= 100
                ? t('bulk.uploads.checking')
                : t('bulk.uploads.progress', {
                    pct: uploadedPct,
                    loaded: formatBytes(send.progress.loaded),
                    total: formatBytes(send.progress.total),
                  })}
          </Text>
        </Stack>
        {uploads.isError && <ErrorAlert error={uploads.error} />}
        {uploads.data && <UploadsList project={project} uploads={uploads.data} />}
      </Stack>
    </Card>
  );
}
