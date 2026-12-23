import { Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { RunDetail } from '../useRuns';
import { DownloadButton } from './DownloadBar';
import { isExcelBook } from './promotedArtifacts';

/** Qué cuenta el libro; da nombre al botón (`results.excel.<content>`). */
type Content = 'plan' | 'check' | 'result' | 'undo' | 'preview';

/**
 * Descarga del libro Excel de una migración o de una vista previa del volcado, para la cabecera de su sección (3.17.0).
 * Las ejecuciones anteriores no lo tienen: no pinta nada.
 */
export function ExcelBook({
  run,
  content,
  primary = false,
}: {
  run: RunDetail;
  content: Content;
  primary?: boolean;
}) {
  const { t } = useTranslation();
  const book = run.artifacts.find(isExcelBook);
  if (!book) return null;
  return (
    <DownloadButton runId={run.id} artifact={book} label={t(`results.excel.${content}`)} primary={primary} />
  );
}

/** Aviso de que el Excel no se pudo generar (`excel: false`): la ejecución no cambia de resultado por eso. */
export function ExcelMissing({ excel }: { excel: boolean | null | undefined }) {
  const { t } = useTranslation();
  if (excel !== false) return null;
  return (
    <Text size="sm" c="dimmed">
      {t('results.excel.missing')}
    </Text>
  );
}
