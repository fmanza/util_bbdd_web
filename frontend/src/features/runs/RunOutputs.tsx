import { Alert, Anchor, Button, Image, SimpleGrid, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { DocumentationOutputs } from './documentation/DocumentationOutputs';
import { fileName } from './results/artifacts';
import { DownloadBar } from './results/DownloadBar';
import { isGraphImage } from './results/promotedArtifacts';
import { ResultSection } from './results/ResultSection';
import { type RunDetail, archiveUrl, downloadUrl, previewUrl } from './useRuns';

/** Máximo de imágenes de la galería; el resto, en el ZIP de los grafos (visor con búsqueda: E3). */
const GALLERY_LIMIT = 12;
/** Tipos que se ofrecen como descarga directa en los informes de la comparación (Fase 6). */
const COMPARE_REPORT_KINDS: readonly string[] = ['word', 'excel', 'markdown', 'sql'];

/**
 * Resultados destacados de la documentación (una sección por formato, `DocumentationOutputs`), los grafos (Fase 5) y
 * la comparación de esquemas (Fase 6).
 *
 * El informe HTML de util_bbdd necesita sus scripts: el iframe permite scripts pero **no** `allow-same-origin`, así
 * que su origen es opaco y no puede leer la SPA, la cookie ni llamar a la API. Se carga desde una URL firmada y
 * temporal (`site_url`, ADR-007) porque ese origen no envía la cookie de sesión.
 */
export function RunOutputs({ run }: { run: RunDetail }) {
  if (run.operation === 'documentation') return <DocumentationOutputs run={run} />;
  if (run.operation === 'compare') return <CompareReports run={run} />;
  if (run.operation === 'relationship_graph') return <GraphGallery run={run} />;
  return null;
}

function CompareReports({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const documents = run.artifacts.filter((a) => COMPARE_REPORT_KINDS.includes(a.kind));
  const hasSql = documents.some((a) => a.kind === 'sql');
  if (!run.site_url && documents.length === 0) return null;
  return (
    <ResultSection
      id="run-reports"
      title={t('runs.outputs.reports')}
      // Secundaria frente a «Diferencias de esquema» (ADR-016, regla 1): plegada, con las descargas en la cabecera; con
      // script SQL se abre para que su aviso (no ejecutado, incluye DROP) se lea antes de descargarlo.
      defaultOpen={hasSql}
      actions={
        <>
          <DownloadBar runId={run.id} artifacts={documents} />
          {run.site_url && (
            <Button component="a" href={run.site_url} target="_blank" rel="noopener noreferrer" size="xs">
              {t('runs.outputs.openSite')}
            </Button>
          )}
        </>
      }
    >
      {hasSql && (
        <Alert color="yellow" title={t('runs.outputs.sqlTitle')}>
          {t('runs.outputs.sqlWarning')}
        </Alert>
      )}
      {run.site_url && (
        <iframe
          title={t('runs.outputs.reportTitle')}
          src={run.site_url}
          sandbox="allow-scripts allow-popups allow-downloads"
          referrerPolicy="no-referrer"
          style={{ width: '100%', height: 640, border: '1px solid var(--mantine-color-default-border)' }}
        />
      )}
    </ResultSection>
  );
}

function GraphGallery({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const graphs = run.artifacts.filter(isGraphImage);
  if (graphs.length === 0) return null;
  return (
    <ResultSection
      id="run-graphs"
      title={t('runs.outputs.graphsTitle')}
      summary={t('runs.outputs.graphs', { count: graphs.length })}
      actions={
        <Button
          component="a"
          href={archiveUrl(run.id, 'graphs')}
          size="xs"
          aria-label={t('runs.outputs.zipLabel', { format: t('runs.outputs.graphsTitle') })}
        >
          {t('runs.outputs.zip')}
        </Button>
      }
    >
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {graphs.slice(0, GALLERY_LIMIT).map((artifact) => (
          <Stack key={artifact.id} gap={4}>
            <Anchor href={downloadUrl(run.id, artifact.id)} size="sm">
              {fileName(artifact)}
            </Anchor>
            <Anchor href={previewUrl(run.id, artifact.id)} target="_blank" rel="noopener noreferrer">
              <Image
                src={previewUrl(run.id, artifact.id)}
                alt={t('runs.outputs.graphAlt', { name: fileName(artifact) })}
                fit="contain"
                h={240}
                bd="1px solid var(--mantine-color-default-border)"
              />
            </Anchor>
          </Stack>
        ))}
      </SimpleGrid>
      {graphs.length > GALLERY_LIMIT && (
        <Text size="sm" c="dimmed">
          {t('runs.outputs.moreGraphs', { count: graphs.length - GALLERY_LIMIT })}
        </Text>
      )}
    </ResultSection>
  );
}
