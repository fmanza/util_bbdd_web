import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { renderWithProviders } from '../../../test/render';
import type { Artifact } from '../useRuns';
import { artifactLanguage, isJsonLines, prettyJson } from './artifacts';
import { CodeView } from './CodeView';
import { DownloadButton } from './DownloadBar';
import { splitArtifacts } from './promotedArtifacts';
import { ResultSection } from './ResultSection';
import { StatTiles } from './StatTiles';

let nextId = 1;
function artifact(path: string, kind: string): Artifact {
  return {
    id: nextId++,
    path,
    kind,
    size_bytes: 10,
    sha256: 'a'.repeat(64),
    mime: 'text/plain',
    previewable: true,
    created_at: '2026-11-29T10:00:00Z',
  };
}

describe('artefactos promovidos (ADR-016, regla 3)', () => {
  it('documentación y comparación sacan Word y Excel; el resto se lista', () => {
    const files = [
      artifact('outputs/word/doc.docx', 'word'),
      artifact('outputs/excel/doc.xlsx', 'excel'),
      artifact('outputs/excel/otro.xlsx', 'excel'),
      artifact('outputs/sql/diff.sql', 'sql'),
      artifact('logs/run.log', 'log'),
    ];
    for (const operation of ['documentation', 'compare']) {
      const { listed, promoted } = splitArtifacts(operation, files);
      expect(listed.map((a) => a.kind)).toEqual(['sql', 'log']);
      expect(promoted).toEqual([
        { group: 'word', count: 1 },
        { group: 'excel', count: 2 },
      ]);
    }
    // Otra operación no saca nada.
    expect(splitArtifacts('noop', files).listed).toHaveLength(5);
  });

  it('el plan saca su script, el volcado su informe y el grafo sus imágenes', () => {
    const plan = splitArtifacts('migrate_plan', [
      artifact('outputs/sql/migracion_oracle.sql', 'sql'),
      artifact('outputs/excel/plan_migracion.xlsx', 'excel'),
      artifact('outputs/plan/plan.json', 'plan'),
    ]);
    expect(plan.listed.map((a) => a.path)).toEqual(['outputs/plan/plan.json']);
    expect(plan.promoted).toEqual([
      { group: 'migrationScript', count: 1 },
      { group: 'excel', count: 1 },
    ]);

    const dump = splitArtifacts('dump_apply', [
      artifact('outputs/excel/volcado.xlsx', 'excel'),
      artifact('outputs/dump/result.json', 'dump'),
    ]);
    expect(dump.listed.map((a) => a.path)).toEqual(['outputs/dump/result.json']);

    const graph = splitArtifacts('relationship_graph', [
      artifact('outputs/graphs/a.svg', 'graphs'),
      artifact('outputs/graphs/b_2.png', 'graphs'),
      artifact('logs/run.log', 'log'),
    ]);
    expect(graph.listed).toHaveLength(1);
    expect(graph.promoted).toEqual([{ group: 'graphs', count: 2 }]);
  });
});

describe('nombres accesibles (WCAG 2.5.3 y 2.4.7)', () => {
  it('el nombre de una descarga incluye su texto visible y el fichero', () => {
    const book = artifact('outputs/excel/doc.xlsx', 'excel');
    renderWithProviders(
      <>
        <DownloadButton runId="r" artifact={book} />
        <DownloadButton runId="r" artifact={book} label="Libro Excel" />
      </>,
    );
    const [plain, labelled] = screen.getAllByRole('link') as [HTMLElement, HTMLElement];
    for (const link of [plain, labelled]) {
      expect(link.getAttribute('aria-label')).toContain(link.textContent);
      expect(link.getAttribute('aria-label')).toContain('Descargar doc.xlsx');
    }
    expect(labelled).toHaveAccessibleName(/^Libro Excel/);
  });

  it('los contadores que filtran tienen el contorno de foco de Mantine', () => {
    renderWithProviders(
      <StatTiles
        tiles={[
          { key: 'a', label: 'Errores', value: 2, onClick: () => undefined },
          { key: 'b', label: 'Total', value: 9 },
        ]}
      />,
    );
    expect(screen.getByRole('button', { name: /Errores/ })).toHaveClass('mantine-focus-auto');
    expect(screen.getAllByRole('button')).toHaveLength(1);
  });
});

describe('lenguaje de la vista previa', () => {
  it('SQL, JSON (también JSON Lines y el log) o texto', () => {
    expect(artifactLanguage({ kind: 'sql', path: 'outputs/sql/a.sql' })).toBe('sql');
    expect(artifactLanguage({ kind: 'bulk', path: 'outputs/bulk/preview.json' })).toBe('json');
    expect(artifactLanguage({ kind: 'audit', path: 'outputs/audit/carga.jsonl' })).toBe('json');
    expect(artifactLanguage({ kind: 'log', path: 'logs/run.log' })).toBe('json');
    expect(artifactLanguage({ kind: 'manifest', path: 'run.json' })).toBe('json');
    expect(artifactLanguage({ kind: 'markdown', path: 'outputs/markdown/a.txt' })).toBe('text');
    expect(isJsonLines({ kind: 'audit', path: 'outputs/audit/carga.jsonl' })).toBe(true);
    expect(isJsonLines({ kind: 'bulk', path: 'outputs/bulk/preview.json' })).toBe(false);
  });

  it('sangra un JSON válido y deja tal cual lo que no lo es', () => {
    expect(prettyJson('{"a":1}')).toBe('{\n  "a": 1\n}');
    expect(prettyJson('{"a":1}\n{"a":2}')).toBe('{"a":1}\n{"a":2}');
  });
});

describe('ResultSection', () => {
  it('pliega y despliega con aria-expanded; plegada no monta el contenido', async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <ResultSection
        id="s"
        title="Plan"
        summary="3 tablas"
        actions={<a href="/x">Descargar</a>}
        defaultOpen={false}
      >
        <p>contenido</p>
      </ResultSection>,
    );
    const toggle = screen.getByRole('button', { name: 'Plan' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('contenido')).not.toBeInTheDocument();
    // Resumen y acciones se ven también plegada.
    expect(screen.getByText('3 tablas')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Descargar' })).toBeInTheDocument();

    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(toggle).toHaveAttribute('aria-controls', 's-body');
    expect(screen.getByText('contenido')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Plan' })).toBeInTheDocument();
  });
});

describe('CodeView', () => {
  it('resalta JSON sangrado y explica JSON Lines', async () => {
    const { unmount } = renderWithProviders(
      <CodeView code='{"rows":3}' language="json" label="Vista previa de preview.json" />,
    );
    await waitFor(() => expect(document.querySelector('.ubw-json .hljs-attr')).not.toBeNull());
    expect(document.querySelector('.ubw-json')?.textContent).toContain('"rows": 3');
    expect(screen.getByRole('button', { name: 'Copiar' })).toBeInTheDocument();
    unmount();

    renderWithProviders(
      <CodeView code={'{"a":1}\n{"a":2}'} language="json" jsonLines label="Vista previa de carga.jsonl" />,
    );
    expect(screen.getByText('JSON Lines: un registro JSON por línea.')).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector('.ubw-json .hljs-number')).not.toBeNull());
  });

  it('el SQL mantiene «Copiar SQL» y la clase .ubw-sql', async () => {
    renderWithProviders(<CodeView code="SELECT 1" language="sql" label="SQL" />);
    expect(screen.getByRole('button', { name: 'Copiar SQL' })).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector('.ubw-sql .hljs-keyword')).not.toBeNull());
  });
});
