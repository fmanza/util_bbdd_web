import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ADMIN, session, stubApi } from '../../../test/api';
import { stubEventSource } from '../../../test/eventSource';
import {
  FINISHED,
  MIGRATION_PLAN,
  MIGRATION_REPORT,
  MYSQL_TARGET,
  PLAN_ID,
  PLAN_RUN,
} from '../../../test/fixtures_runs';
import { renderRoute } from '../../../test/render';

// Web 3.17.0: libro Excel del plan, de su destino y de la vista previa del volcado.
const RUN_ID = '01JEXCELEXCELEXCELEXCELEXC';

const artifact = (id: number, path: string, kind: string) => ({
  id,
  path,
  kind,
  size_bytes: 10,
  sha256: 'a'.repeat(64),
  mime: 'text/plain',
  previewable: false,
  created_at: '2026-12-23T10:00:00Z',
});

const DUMP_PREVIEW = {
  source_engine: 'postgresql',
  target_engine: 'mysql',
  source_schema: null,
  target_schema: null,
  truncate_target: false,
  constraints_managed: true,
  load_order: [],
  cycles: [],
  structure_hash: 'h',
  tables: [],
};
const UNDO_REPORT = {
  dry_run: false,
  complete: true,
  cancelled: false,
  undone: [],
  kept: [],
  apply_run: PLAN_ID,
  confirm_text: 'destino',
};

interface Case {
  operation: string;
  params: Record<string, unknown>;
  report: string;
  body: object;
  file: string;
  region: string;
  label: string;
}

const APPLY = { plan_run: PLAN_ID, target_connection: 'destino' };
const TARGET_FILE = 'resultado_migracion.xlsx';
const CASES: Case[] = [
  {
    operation: 'migrate_plan',
    params: PLAN_RUN.params,
    report: 'plan',
    body: MIGRATION_PLAN,
    file: 'plan_migracion.xlsx',
    region: 'Plan de migración',
    label: 'Plan (Excel)',
  },
  {
    operation: 'migrate_apply',
    params: { ...APPLY, mode: 'dry_run' },
    report: 'migration-report',
    body: MIGRATION_REPORT,
    file: TARGET_FILE,
    region: 'Modo seco de la migración',
    label: 'Comprobación (Excel)',
  },
  {
    operation: 'migrate_apply',
    params: { ...APPLY, mode: 'apply' },
    report: 'migration-report',
    body: { ...MIGRATION_REPORT, mode: 'apply', applied: 2 },
    file: TARGET_FILE,
    region: 'Aplicación de la migración',
    label: 'Resultado (Excel)',
  },
  {
    operation: 'migrate_undo',
    params: { apply_run: PLAN_ID, mode: 'apply' },
    report: 'undo-report',
    body: UNDO_REPORT,
    file: TARGET_FILE,
    region: 'Borrado de lo creado',
    label: 'Informe (Excel)',
  },
  {
    operation: 'dump_preview',
    params: { source_connection: 'origen', target_connection: 'destino' },
    report: 'dump-preview',
    body: DUMP_PREVIEW,
    file: 'vista_previa_volcado.xlsx',
    region: 'Vista previa del volcado',
    label: 'Vista previa (Excel)',
  },
];

function stubRun({ operation, params, report, body, file }: Case, excel: boolean | null) {
  stubEventSource();
  const artifacts = [artifact(70, 'logs/run.log', 'log')];
  if (excel) artifacts.push(artifact(71, `outputs/excel/${file}`, 'excel'));
  stubApi({
    ...session(ADMIN),
    [`GET /api/v1/runs/${RUN_ID}`]: {
      body: { ...FINISHED, id: RUN_ID, operation, params, artifacts, my_role: 'owner' },
    },
    [`GET /api/v1/runs/${RUN_ID}/${report}`]: { body: { ...body, excel } },
    'GET /api/v1/projects/5/connections': { body: [MYSQL_TARGET] },
    'GET /api/v1/projects/5/runs': { body: { items: [], total: 0 } },
  });
}

describe('libro Excel de una ejecución', () => {
  it.each(CASES)('$operation ($region): se descarga en su cabecera y no se repite', async (item) => {
    stubRun(item, true);

    renderRoute(`/runs/${RUN_ID}`);

    const region = await screen.findByRole('region', { name: item.region });
    const link = within(region).getByRole('link', {
      name: (name) => name.startsWith(item.label) && name.endsWith(`: Descargar ${item.file}`),
    });
    expect(link).toHaveAttribute('href', `/api/v1/runs/${RUN_ID}/artifacts/71`);
    expect(link).toHaveTextContent(item.label);
    expect(screen.getByText('1 libro Excel: descárgalo en su sección.')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: new RegExp(item.file) })).toHaveLength(1);
  });

  it.each(CASES)('$operation ($region): si no se pudo generar, lo dice', async (item) => {
    stubRun(item, false);

    renderRoute(`/runs/${RUN_ID}`);

    expect(
      await screen.findByText('No se pudo generar el Excel. El resultado no cambia.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /\.xlsx/ })).not.toBeInTheDocument();
  });

  it('una ejecución anterior a la 3.17.0 no avisa de nada', async () => {
    stubRun(CASES[0] as Case, null);

    renderRoute(`/runs/${RUN_ID}`);

    expect(await screen.findByText('postgresql (public) → mysql')).toBeInTheDocument();
    expect(screen.queryByText(/No se pudo generar el Excel/)).not.toBeInTheDocument();
  });
});
