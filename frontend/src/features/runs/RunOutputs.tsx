import { Alert, Button, Group, Stack, Title } from '@mantine/core';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import { DocumentationOutputs } from './documentation/DocumentationOutputs';
import { fileName } from './results/artifacts';
import { groupGraphs } from './graphs/graphGroups';
import { DownloadBar } from './results/DownloadBar';
import { ImageViewer } from './results/ImageViewer';
import { MasterDetail } from './results/MasterDetail';
import { isGraphImage } from './results/promotedArtifacts';
import { ResultSection } from './results/ResultSection';
import { type RunDetail, archiveUrl, previewUrl } from './useRuns';
import { operationTopic } from '../../help/helpMap';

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
  if (run.operation === 'relationship_graph') return <GraphBrowser run={run} />;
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
      help={operationTopic('compare')}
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

function GraphBrowser({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  // Solo cuando cambian los artefactos (no en cada clic de zoom): con 3 300 imágenes, agrupar cuesta.
  const images = useMemo(() => run.artifacts.filter(isGraphImage), [run.artifacts]);
  const groups = useMemo(() => groupGraphs(images), [images]);
  if (images.length === 0) return null;
  return (
    <ResultSection
      id="run-graphs"
      help={operationTopic('relationship_graph')}
      title={t('runs.outputs.graphsTitle')}
      summary={t('runs.outputs.graphsSummary', { count: images.length, tables: groups.length })}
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
      {/* Con miles de imágenes: una tabla cada vez, buscando por su nombre (ADR-016, reglas 2 y 8). */}
      <MasterDetail
        items={groups}
        itemKey={(g) => g.table}
        itemLabel={(g) => g.table}
        itemDescription={(g) =>
          g.pages.length > 1 ? t('runs.outputs.graphPages', { count: g.pages.length }) : undefined
        }
        listLabel={t('runs.outputs.graphTables')}
        searchLabel={t('runs.outputs.graphSearch')}
        letters
        renderDetail={(g) => (
          <Stack gap="md">
            <Group justify="space-between">
              <Title order={4}>{g.table}</Title>
              <DownloadBar runId={run.id} artifacts={g.pages} />
            </Group>
            {g.pages.map((artifact, index) => (
              <ImageViewer
                key={artifact.id}
                src={previewUrl(run.id, artifact.id)}
                alt={t('runs.outputs.graphAlt', { name: fileName(artifact) })}
                title={
                  g.pages.length > 1
                    ? t('runs.outputs.graphPage', { page: index + 1, total: g.pages.length })
                    : fileName(artifact)
                }
              />
            ))}
          </Stack>
        )}
      />
    </ResultSection>
  );
}
