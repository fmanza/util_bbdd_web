import { Code, Group, ScrollArea, Stack, Text } from '@mantine/core';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { CopyIcon } from '../../../components/CopyIcon';
import { FRAME_PALETTES, type FrameScheme } from '../documentation/frameTheme';
import { type CodeLanguage, loadHighlighter, MAX_HIGHLIGHT_CHARS } from '../sqlHighlight';
import { prettyJson } from './artifacts';

/** Colores del resaltado: los de los iframes de Markdown, que cumplen AA (`frameTheme.test.ts`). */
function schemeStyle(scheme: FrameScheme): string {
  const p = FRAME_PALETTES[scheme];
  const root = `[data-mantine-color-scheme='${scheme}'] .ubw-code`;
  return `
${root} :is(.hljs-keyword, .hljs-built_in, .hljs-attr) { color: ${p.keyword}; }
${root} .hljs-type { color: ${p.type}; }
${root} .hljs-string { color: ${p.string}; }
${root} :is(.hljs-number, .hljs-literal) { color: ${p.number}; }
${root} .hljs-comment { color: ${p.comment}; }`;
}

const STYLE = `${schemeStyle('light')}${schemeStyle('dark')}
.ubw-code :is(.hljs-keyword, .hljs-built_in) { font-weight: 600; }
.ubw-code .hljs-comment { font-style: italic; }
`;

/**
 * Código con resaltado, sin scroll propio (lo pone el contenedor). La salida de `highlight.js` es segura como HTML
 * (escapa el código); hasta que carga, o por encima de `MAX_HIGHLIGHT_CHARS`, se muestra el texto plano.
 */
export function HighlightedCode({ code, language }: { code: string; language: CodeLanguage }) {
  const [html, setHtml] = useState<{ code: string; language: CodeLanguage; html: string } | null>(null);
  const highlight = language !== 'text' && code.length <= MAX_HIGHLIGHT_CHARS;
  useEffect(() => {
    if (!highlight) return undefined;
    let alive = true;
    void loadHighlighter(language).then((fn) => {
      if (alive) setHtml({ code, language, html: fn(code) });
    });
    return () => {
      alive = false;
    };
  }, [code, language, highlight]);

  return (
    <div className={`ubw-code ubw-${language}`}>
      <style>{STYLE}</style>
      {highlight && html?.code === code && html.language === language ? (
        <Code block>
          <span dangerouslySetInnerHTML={{ __html: html.html }} />
        </Code>
      ) : (
        <Code block>{code}</Code>
      )}
    </div>
  );
}

interface CodeViewProps {
  code: string;
  language: CodeLanguage;
  /** Nombre accesible del área con scroll (p. ej. «Vista previa de outputs/bulk/preview.json»). */
  label: string;
  /** Alto del área; `auto` crece hasta `maxHeight`. */
  height?: number;
  /** JSON Lines: se explica el formato encima del código. */
  jsonLines?: boolean;
}

/** Visor de código común de las ejecuciones (regla del proyecto): resaltado, «Copiar» en texto plano y scroll. */
export function CodeView({ code, language, label, height = 420, jsonLines = false }: CodeViewProps) {
  const { t } = useTranslation();
  const shown = useMemo(
    () => (language === 'json' && !jsonLines ? prettyJson(code) : code),
    [code, language, jsonLines],
  );
  const copyLabel = t(language === 'sql' ? 'runs.artifactsBrowser.copySql' : 'runs.code.copy');
  return (
    <Stack gap={4}>
      <Group justify={jsonLines ? 'space-between' : 'flex-end'} wrap="nowrap">
        {jsonLines && (
          <Text size="xs" c="dimmed">
            {t('runs.code.jsonLines')}
          </Text>
        )}
        <CopyIcon value={code} label={copyLabel} copiedLabel={t('runs.artifactsBrowser.copied')} />
      </Group>
      {/* Alto máximo, no fijo: un fichero corto no deja un hueco en blanco (revisión visual E1). */}
      <div role="region" aria-label={label}>
        <ScrollArea.Autosize mah={height}>
          <HighlightedCode code={shown} language={language} />
        </ScrollArea.Autosize>
      </div>
    </Stack>
  );
}
