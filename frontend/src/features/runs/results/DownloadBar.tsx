import { Button, Group } from '@mantine/core';
import { IconDownload } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

import { formatBytes } from '../../../components/format';
import { type Artifact, downloadUrl } from '../useRuns';
import { fileName } from './artifacts';

/**
 * Descarga de un artefacto como botón (ADR-016). `primary`: el fichero principal de la operación (script SQL, informe
 * del volcado…), relleno; el resto, ligero.
 */
export function DownloadButton({
  runId,
  artifact,
  label,
  primary = false,
}: {
  runId: string;
  artifact: Artifact;
  /** Texto del botón; por defecto, el nombre del fichero. */
  label?: string;
  primary?: boolean;
}) {
  const { t } = useTranslation();
  const name = fileName(artifact);
  const size = formatBytes(artifact.size_bytes);
  return (
    <Button
      component="a"
      href={downloadUrl(runId, artifact.id)}
      variant={primary ? 'filled' : 'light'}
      size="xs"
      leftSection={<IconDownload size={14} aria-hidden />}
      // El nombre incluye el texto visible, para quien maneja la página con la voz (WCAG 2.5.3).
      aria-label={
        label
          ? t('runs.outputs.downloadAs', { label, size, name })
          : t('runs.outputs.downloadSized', { name, size })
      }
    >
      {label ?? name} ({size})
    </Button>
  );
}

/** Varias descargas en línea (informes de la comparación, ficheros de un formato de la documentación…). */
export function DownloadBar({ runId, artifacts }: { runId: string; artifacts: Artifact[] }) {
  if (artifacts.length === 0) return null;
  return (
    <Group gap="xs">
      {artifacts.map((artifact) => (
        <DownloadButton key={artifact.id} runId={runId} artifact={artifact} />
      ))}
    </Group>
  );
}
