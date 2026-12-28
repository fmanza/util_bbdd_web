import { Button, Code, Group, Stack, Text, Title } from '@mantine/core';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useResolvedColorScheme } from '../../app/colorScheme';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { formatBytes } from '../../components/format';
import { frameBaseStyle } from './documentation/frameTheme';
import { highlightStyle } from './documentation/markdownFrame';
import { stripFrontMatter } from './markdown';
import { renderMermaidBlocks } from './mermaid';
import { artifactLanguage, isJsonLines } from './results/artifacts';
import { CodeView } from './results/CodeView';
import { MasterDetail } from './results/MasterDetail';
import { splitArtifacts } from './results/promotedArtifacts';
import { highlightSqlBlocks } from './sqlHighlight';
import { type Artifact, downloadUrl, previewUrl, useArtifactText } from './useRuns';

// HTML y SVG se muestran en un iframe aislado: sin `allow-scripts` ni `allow-same-origin` (origen opaco); la API
// añade además una CSP `sandbox`.
const SANDBOXED = new Set(['html', 'graphs']);
// Markdown: `marked` (cargado bajo demanda) genera HTML que se muestra en otro iframe `sandbox=""` con una CSP que
// bloquea cualquier recurso externo; así el HTML incrustado en el Markdown no ejecuta nada ni hace peticiones. Los
// bloques `mermaid` llegan ya como SVG (`renderMermaidBlocks`).
const MARKDOWN_CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'";
/** Máximo de la vista previa de la API (`PREVIEW_MAX_BYTES`, 413 por encima): más grande, ni se pide. */
export const PREVIEW_MAX_BYTES = 2 * 1024 * 1024;
const KIND_ORDER = ['html', 'markdown', 'sql', 'graphs', 'word', 'excel', 'log', 'manifest', 'other'];

export function MarkdownPreview({ title, source }: { title: string; source: string }) {
  // Tema efectivo en las dependencias: al cambiarlo se vuelven a dibujar los diagramas y el documento (1.21.0). El
  // tema se guarda junto al HTML que se dibujó con él: el iframe cambia una sola vez, con estilos y diagramas a la par.
  const scheme = useResolvedColorScheme();
  const [rendered, setRendered] = useState<{ scheme: 'light' | 'dark'; html: string } | null>(null);
  useEffect(() => {
    let alive = true;
    void import('marked').then(async ({ marked }) => {
      // Bloques ```sql resaltados como en el visor de la documentación; `highlight.js` escapa el código.
      const html = await highlightSqlBlocks(
        await renderMermaidBlocks(await marked.parse(stripFrontMatter(source), { gfm: true }), scheme),
      );
      if (alive) setRendered({ scheme, html });
    });
    return () => {
      alive = false;
    };
  }, [source, scheme]);

  if (rendered === null) return <Loading size="sm" />;
  return (
    <iframe
      title={title}
      sandbox=""
      referrerPolicy="no-referrer"
      srcDoc={`<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${MARKDOWN_CSP}"><style>${frameBaseStyle(rendered.scheme)}${highlightStyle(rendered.scheme)}</style>${rendered.html}`}
      style={{ width: '100%', height: 420, border: '1px solid var(--mantine-color-default-border)' }}
    />
  );
}

function Preview({ runId, artifact }: { runId: string; artifact: Artifact }) {
  const { t } = useTranslation();
  const sandboxed = SANDBOXED.has(artifact.kind);
  const tooLarge = artifact.size_bytes > PREVIEW_MAX_BYTES;
  const text = useArtifactText(runId, artifact.previewable && !sandboxed && !tooLarge ? artifact : null);

  if (!artifact.previewable) {
    return <Text c="dimmed">{t('runs.artifactsBrowser.noPreview')}</Text>;
  }
  if (tooLarge) {
    // Sin pedir la vista previa (la API respondería 413): se explica con el tamaño y el límite, sin alerta de error.
    return (
      <Text c="dimmed">
        {t('runs.artifactsBrowser.tooLarge', {
          size: formatBytes(artifact.size_bytes),
          max: formatBytes(PREVIEW_MAX_BYTES),
        })}
      </Text>
    );
  }
  if (sandboxed) {
    return (
      <iframe
        title={t('runs.artifactsBrowser.previewOf', { path: artifact.path })}
        src={previewUrl(runId, artifact.id)}
        sandbox=""
        referrerPolicy="no-referrer"
        style={{ width: '100%', height: 420, border: '1px solid var(--mantine-color-default-border)' }}
      />
    );
  }
  if (text.isPending) return <Loading size="sm" />;
  if (text.isError) return <ErrorAlert error={text.error} />;
  if (artifact.kind === 'markdown') {
    return (
      <MarkdownPreview
        title={t('runs.artifactsBrowser.previewOf', { path: artifact.path })}
        source={text.data}
      />
    );
  }
  // SQL, JSON, JSON Lines, log y texto con el visor común: resaltado y «Copiar» en texto plano (ADR-016).
  return (
    <CodeView
      code={text.data}
      language={artifactLanguage(artifact)}
      jsonLines={isJsonLines(artifact)}
      label={t('runs.artifactsBrowser.previewOf', { path: artifact.path })}
    />
  );
}

/**
 * Navegador de artefactos de una ejecución: lista por tipo y vista previa. Los artefactos que se ven en su sección de
 * resultados (sitio HTML, Markdown, Word, Excel, grafos, script de la migración, informe del volcado) no se listan:
 * se dice cuántos hay y dónde (`splitArtifacts`).
 */
export function ArtifactBrowser({
  runId,
  operation,
  artifacts,
}: {
  runId: string;
  operation: string;
  artifacts: Artifact[];
}) {
  const { t } = useTranslation();
  const { listed, promoted } = splitArtifacts(operation, artifacts);
  const sorted = [...listed].sort(
    (a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || a.path.localeCompare(b.path),
  );
  // Abierto al entrar: el primero con vista previa.
  const initial = sorted.find((a) => a.previewable);

  if (artifacts.length === 0) {
    return <Text c="dimmed">{t('runs.artifactsBrowser.empty')}</Text>;
  }
  const elsewhere = promoted.map(({ group, count }) => (
    <Text key={group} size="xs" c="dimmed" px="sm">
      {t(`runs.artifactsBrowser.promoted.${group}`, { count })}
    </Text>
  ));
  if (sorted.length === 0) return <Stack gap={2}>{elsewhere}</Stack>;
  return (
    <MasterDetail
      items={sorted}
      itemKey={(a) => String(a.id)}
      itemLabel={(a) => a.path.split('/').at(-1) ?? a.path}
      itemDescription={(a) =>
        `${t(`runs.kinds.${a.kind}`, { defaultValue: a.kind })} · ${formatBytes(a.size_bytes)}`
      }
      initialKey={initial === undefined ? undefined : String(initial.id)}
      listLabel={t('runs.artifactsBrowser.list')}
      searchLabel={t('runs.artifactsBrowser.search')}
      footer={elsewhere}
      renderDetail={(selected) => (
        <Stack>
          <Group justify="space-between">
            <Title order={4}>
              <Code>{selected.path}</Code>
            </Title>
            <Button
              component="a"
              href={downloadUrl(runId, selected.id)}
              size="xs"
              variant="light"
              aria-label={t('runs.artifactsBrowser.downloadLabel', { path: selected.path })}
            >
              {t('runs.artifactsBrowser.download')}
            </Button>
          </Group>
          <Preview runId={runId} artifact={selected} />
          <Text size="xs" c="dimmed">
            SHA-256 {selected.sha256.slice(0, 16)}…
          </Text>
        </Stack>
      )}
    />
  );
}
