import { Alert, Anchor, Badge, Button, List, Stack, Text } from '@mantine/core';
import { type ReactNode, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';

import { formatBytes } from '../../../components/format';
import { DownloadBar, DownloadButton } from '../results/DownloadBar';
import { ResultSection } from '../results/ResultSection';
import {
  type Artifact,
  type DocumentationFormat,
  type RunDetail,
  MARKDOWN_DOC_ROOT,
  archiveUrl,
  downloadUrl,
  isActive,
  useMarkdownPages,
} from '../useRuns';
import { frameLang } from './markdownFrame';
import { MarkdownViewer } from './MarkdownViewer';
import { buildPages, pagesFromIndex } from './markdownNav';
import { operationTopic } from '../../../help/helpMap';

/** Orden de las tarjetas y valor por defecto de cada casilla del formulario (`DocumentationParams`). */
const FORMATS: readonly { format: DocumentationFormat; byDefault: boolean }[] = [
  { format: 'word', byDefault: true },
  { format: 'excel', byDefault: true },
  { format: 'html', byDefault: true },
  { format: 'markdown', byDefault: false },
];

/** Formatos de la tarjeta: los pedidos (`params`) y, en ejecuciones antiguas o fallidas, los que dejaron ficheros. */
function documentationFormats(run: RunDetail): DocumentationFormat[] {
  return FORMATS.filter(({ format, byDefault }) => {
    const requested = (run.params[format] as boolean | undefined) ?? byDefault;
    const produced = run.artifacts.some((a) => a.kind === format);
    // Una ejecución que no terminó bien solo enseña lo que llegó a generar.
    return produced || (requested && run.status === 'succeeded');
  }).map(({ format }) => format);
}

interface FormatCardProps {
  run: RunDetail;
  format: DocumentationFormat;
  files: Artifact[];
  actions?: ReactNode;
  /** Abierta al entrar (por defecto plegada; el Markdown se abre con un enlace `?md=`). */
  defaultOpen?: boolean;
  children?: ReactNode;
}

/**
 * Estructura común de las tarjetas (una `ResultSection` plegada al entrar, ADR-016): título, plantilla, recuento y ZIP
 * siempre visibles; descripción, avisos y contenido propio al desplegarla.
 */
function FormatCard({ run, format, files, actions, defaultOpen = false, children }: FormatCardProps) {
  const { t } = useTranslation();
  const warnings = run.warnings_by_format?.[format] ?? [];
  const template = run.templates_applied?.[format];
  const size = files.reduce((total, a) => total + a.size_bytes, 0);
  return (
    <ResultSection
      id={`run-output-${format}`}
      help={operationTopic('documentation')}
      title={t(`runs.outputs.formats.${format}.title`)}
      defaultOpen={defaultOpen}
      badges={
        <>
          {template === true && <Badge variant="light">{t('runs.outputs.withTemplate')}</Badge>}
          {/* Los avisos se leen al desplegarla; plegada, el distintivo dice que los hay (AUDIT_CODE E1). */}
          {warnings.length > 0 && (
            <Badge color="yellow" variant="light">
              {t('runs.outputs.warningsBadge', { count: warnings.length })}
            </Badge>
          )}
        </>
      }
      summary={
        files.length > 0
          ? t('runs.outputs.filesSummary', { count: files.length, size: formatBytes(size) })
          : t('runs.outputs.noFiles')
      }
      actions={
        <>
          {actions}
          {files.length > 0 && (
            <Button
              component="a"
              href={archiveUrl(run.id, format)}
              size="xs"
              variant="default"
              aria-label={t('runs.outputs.zipLabel', { format: t(`runs.outputs.formats.${format}.title`) })}
            >
              {t('runs.outputs.zip')}
            </Button>
          )}
        </>
      }
    >
      <Text size="sm">{t(`runs.outputs.formats.${format}.description`)}</Text>
      {warnings.length > 0 && (
        <Alert color="yellow" title={t('runs.outputs.formatWarnings')}>
          <List size="sm">
            {warnings.map((warning) => (
              <List.Item key={warning}>{warning}</List.Item>
            ))}
          </List>
        </Alert>
      )}
      {children}
    </ResultSection>
  );
}

function HtmlCard({ run, files }: { run: RunDetail; files: Artifact[] }) {
  const { t } = useTranslation();
  // El sitio de util_bbdd necesita sus scripts (navegación y resaltado SQL): el iframe permite scripts pero **no**
  // `allow-same-origin`, así que su origen es opaco y no puede leer la SPA, la cookie ni llamar a la API. Se carga desde
  // una URL firmada y temporal (`site_url`, ADR-007) porque ese origen no envía la cookie de sesión.
  return (
    <FormatCard
      run={run}
      format="html"
      files={files}
      actions={
        run.site_url && (
          <Button component="a" href={run.site_url} target="_blank" rel="noopener noreferrer" size="xs">
            {t('runs.outputs.openSite')}
          </Button>
        )
      }
    >
      {run.site_url && (
        <iframe
          title={t('runs.outputs.siteTitle')}
          src={run.site_url}
          sandbox="allow-scripts allow-popups allow-downloads"
          referrerPolicy="no-referrer"
          style={{
            width: '100%',
            // 1.15.0: casi toda la ventana, nunca menos de 640 px
            height: 'max(640px, calc(100vh - 220px))',
            border: '1px solid var(--mantine-color-default-border)',
          }}
        />
      )}
    </FormatCard>
  );
}

function MarkdownCard({ run, files }: { run: RunDetail; files: Artifact[] }) {
  const { t } = useTranslation();
  // Un enlace compartible a una página (`?md=`) abre la sección directamente.
  const [searchParams] = useSearchParams();
  const hasPages = files.some((a) => a.previewable && a.path.endsWith('.md'));
  const index = useMarkdownPages(run.id, hasPages);
  // Índice de util_bbdd 5.4.0 (G51) si lo hay; si no (o si falla), el árbol deducido de las rutas (5.3.0).
  const pages = useMemo(
    () => (index.data?.source === 'manifest' ? pagesFromIndex(index.data.pages, files) : buildPages(files)),
    [index.data, files],
  );
  // Ficheros auxiliares (catálogo, ficheros para IA, configuración del sitio): solo descarga.
  const auxiliary = files.filter((a) => !a.previewable && !a.path.includes('/assets/'));
  // README.md (util_bbdd 5.5.0): cómo ver la documentación fuera de la web; va en el ZIP, fuera de docs/
  const readme = files.find((a) => a.path === `${MARKDOWN_DOC_ROOT}README.md`);
  return (
    <FormatCard run={run} format="markdown" files={files} defaultOpen={searchParams.has('md')}>
      {pages.length > 0 && (
        <Text size="xs" c="dimmed">
          {t('runs.outputs.markdownPages', { count: pages.length })}
        </Text>
      )}
      {readme && (
        <Alert color="blue" variant="light" title={t('runs.outputs.readmeTitle')}>
          <Stack gap={4}>
            <Text size="sm">{t('runs.outputs.readmeHint')}</Text>
            <Anchor href={downloadUrl(run.id, readme.id)} size="sm">
              {t('runs.outputs.readmeDownload')}
            </Anchor>
          </Stack>
        </Alert>
      )}
      {auxiliary.length > 0 && (
        <Stack gap={4}>
          <Text size="sm" fw={500}>
            {t('runs.outputs.auxiliaryFiles')}
          </Text>
          <DownloadBar runId={run.id} artifacts={auxiliary} />
        </Stack>
      )}
      {hasPages && index.isPending ? (
        <Text size="sm">{t('common.loading')}</Text>
      ) : (
        pages.length > 0 && (
          <MarkdownViewer
            runId={run.id}
            artifacts={files}
            pages={pages}
            lang={frameLang(run.params.locale)}
          />
        )
      )}
    </FormatCard>
  );
}

/**
 * Resultados de una documentación: una tarjeta por formato pedido (Word, Excel, HTML y Markdown), cada una con su
 * descripción, sus ficheros, sus avisos y su ZIP (`GET /runs/{id}/archive?format=`).
 */
export function DocumentationOutputs({ run }: { run: RunDetail }) {
  // Listas estables por formato: el visor Markdown memoriza su árbol a partir de ellas.
  const byFormat = useMemo(() => {
    const groups = new Map<string, Artifact[]>();
    for (const artifact of run.artifacts)
      groups.set(artifact.kind, [...(groups.get(artifact.kind) ?? []), artifact]);
    return groups;
  }, [run.artifacts]);
  if (isActive(run.status)) return null;
  const formats = documentationFormats(run);
  if (formats.length === 0) return null;
  const files = (format: DocumentationFormat) => byFormat.get(format) ?? [];
  return (
    <Stack>
      {formats.map((format) => {
        if (format === 'html') return <HtmlCard key={format} run={run} files={files(format)} />;
        if (format === 'markdown') return <MarkdownCard key={format} run={run} files={files(format)} />;
        // Word y Excel: con un solo fichero, su descarga va en la cabecera (visible plegada); con varios, dentro.
        const single = files(format).length === 1 ? files(format)[0] : undefined;
        return (
          <FormatCard
            key={format}
            run={run}
            format={format}
            files={files(format)}
            actions={single && <DownloadButton runId={run.id} artifact={single} primary />}
          >
            {!single && <DownloadBar runId={run.id} artifacts={files(format)} />}
          </FormatCard>
        );
      })}
    </Stack>
  );
}
