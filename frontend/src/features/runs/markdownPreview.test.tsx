import { act, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { Providers } from '../../app/Providers';
import { ArtifactBrowser, MarkdownPreview, PREVIEW_MAX_BYTES } from './ArtifactBrowser';
import { FRAME_PALETTES } from './documentation/frameTheme';

// Los diagramas se marcan con el tema con el que se dibujaron (Mermaid real no corre en jsdom).
vi.mock('./mermaid', () => ({
  renderMermaidBlocks: (html: string, scheme: 'light' | 'dark' = 'light') =>
    Promise.resolve(`${html}<!--mermaid:${scheme}-->`),
}));

function switchToDark() {
  localStorage.setItem('ubw-color-scheme', 'dark');
  window.dispatchEvent(
    new StorageEvent('storage', { key: 'ubw-color-scheme', newValue: 'dark', storageArea: localStorage }),
  );
}

describe('MarkdownPreview', () => {
  it('al cambiar de tema vuelve a dibujar el documento una sola vez, con estilos y diagramas a la par', async () => {
    render(
      <Providers env="test">
        <MarkdownPreview title="Vista previa" source={'# Hola'} />
      </Providers>,
    );
    const frame = await screen.findByTitle('Vista previa');
    await waitFor(() => expect(frame.getAttribute('srcdoc')).toContain('<!--mermaid:light-->'));
    expect(frame.getAttribute('srcdoc')).toContain(FRAME_PALETTES.light.background);

    const seen: string[] = [];
    const observer = new MutationObserver(() => seen.push(frame.getAttribute('srcdoc') ?? ''));
    observer.observe(frame, { attributes: true, attributeFilter: ['srcdoc'] });
    act(switchToDark);

    await waitFor(() => expect(frame.getAttribute('srcdoc')).toContain('<!--mermaid:dark-->'));
    observer.disconnect();
    expect(frame.getAttribute('srcdoc')).toContain(FRAME_PALETTES.dark.background);
    // Sin un paso intermedio con estilos oscuros y diagramas claros (dos recargas del iframe).
    expect(seen).toHaveLength(1);
  });
});

describe('Vista previa de artefactos', () => {
  it('resalta los bloques ```sql del Markdown', async () => {
    render(
      <Providers env="test">
        <MarkdownPreview title="Vista previa" source={['```sql', 'SELECT 1;', '```'].join('\n')} />
      </Providers>,
    );
    const frame = await screen.findByTitle('Vista previa');
    await waitFor(() => expect(frame.getAttribute('srcdoc')).toContain('hljs-keyword'));
    expect(frame.getAttribute('srcdoc')).toContain('.hljs-keyword,.hljs-built_in{color:');
  });

  it('un artefacto de más de 2 MB no se pide: dice su tamaño y el límite', () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);
    render(
      <Providers env="test">
        <ArtifactBrowser
          runId="r1"
          operation="migrate_plan"
          artifacts={[
            {
              id: 1,
              path: 'outputs/plan/migration_plan.json',
              kind: 'plan',
              mime: 'application/json',
              size_bytes: PREVIEW_MAX_BYTES + 1,
              sha256: 'a'.repeat(64),
              created_at: '2026-12-01T00:00:00Z',
              previewable: true,
            },
          ]}
        />
      </Providers>,
    );
    expect(screen.getByText(/la vista previa admite hasta 2 MB/)).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
