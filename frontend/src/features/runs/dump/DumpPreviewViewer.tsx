import {
  Alert,
  Anchor,
  Badge,
  Button,
  Checkbox,
  Group,
  List,
  NativeSelect,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import type { TFunction } from 'i18next';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { DataTable } from '../../../components/DataTable';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { Modal } from '../../../components/Modal';
import { ScrollTable } from '../../../components/ScrollTable';
import { formatDateTime } from '../../../components/format';
import { type Column, SHORT_LIST } from '../../../components/tableState';
import { can, useMe } from '../../auth/useAuth';
import { useProjectConnections } from '../../projects/useProjects';
import { RunStatusBadge } from '../RunStatusBadge';
import { TableFilterSummary } from '../TableFilterSummary';
import { PreviewTables } from './DumpTables';
import { namesList } from './dumpIssues';
import { type RunDetail, useLaunchRun } from '../useRuns';
import {
  type DumpPreview,
  PREVIEW_MAX_AGE_MS,
  rowsToDelete,
  TRUNCATE_WORD,
  useDumpPreview,
  usePreviewDumps,
} from './useDump';
import { NO_CLIP_BADGE } from '../results/badges';
import type { CsvCell } from '../results/csv';
import { CsvButtons } from '../results/CsvButtons';
import { ExcelBook, ExcelMissing } from '../results/ExcelBook';
import { ResultSection } from '../results/ResultSection';
import { operationTopic } from '../../../help/helpMap';

function Warnings({ preview }: { preview: DumpPreview }) {
  const { t } = useTranslation();
  const missing = preview.tables.filter((table) => table.target_table === null);
  const required = preview.tables.filter((table) => table.missing_target_columns.length > 0);
  const notEmpty = preview.tables.filter((table) => (table.target_rows ?? 0) > 0);
  // Como mucho 10 nombres por aviso: el resto, en la tabla con su filtro (ADR-016).
  const names = (tables: DumpPreview['tables']) =>
    namesList(
      tables.map((x) => x.table),
      (count) => t('results.andMore', { count }),
    );
  const items = [
    ...(missing.length
      ? [t('dump.warnings.missingTables', { tables: names(missing), count: missing.length })]
      : []),
    ...(required.length
      ? [t('dump.warnings.requiredColumns', { tables: names(required), count: required.length })]
      : []),
    ...(!preview.truncate_target && notEmpty.length
      ? [t('dump.warnings.append', { tables: names(notEmpty), count: notEmpty.length })]
      : []),
    ...(preview.cycles.length ? [t('dump.warnings.cycles', { count: preview.cycles.length })] : []),
    ...(preview.constraints_managed
      ? []
      : [t('dump.warnings.noConstraints', { engine: preview.target_engine })]),
  ];
  if (items.length === 0) return null;
  return (
    <Alert color="yellow" title={t('dump.warnings.title')}>
      <List size="sm">
        {items.map((item) => (
          <List.Item key={item}>{item}</List.Item>
        ))}
      </List>
    </Alert>
  );
}

type PlanWarning = NonNullable<DumpPreview['warnings']>[number];

/** Con vaciado: tablas hijas por FK que no entran en el volcado. */
const OUTSIDE_CHILDREN = 'TRUNCATE_OUTSIDE_CHILDREN';
/** Con vaciado en MariaDB/MySQL: puede haber hijas que el usuario de la conexión no ve (util_bbdd 11.1.0). */
const UNKNOWN_CHILDREN = 'TRUNCATE_CHILDREN_UNKNOWN';
/** Límites de la lectura consistente en este origen (util_bbdd 9.10.0). */
const CONSISTENT_READ = 'CONSISTENT_READ_';

/**
 * Avisos del plan de util_bbdd que la vista previa no muestra por su cuenta (3.3.0, util_bbdd 9.1.0): tipos que pueden
 * no caber, LOB a texto, zona horaria, tipos no legibles… El texto viene de util_bbdd (en español); la etiqueta, del
 * código.
 */
function PlanWarnings({
  warnings,
  title,
  file,
  color = 'yellow',
}: {
  warnings: PlanWarning[];
  title: string;
  /** Nombre del CSV, sin extensión. */
  file: string;
  color?: string;
}) {
  if (warnings.length === 0) return null;
  return (
    <Alert color={color} title={title}>
      {warnings.length > SHORT_LIST ? (
        <WarningsTable warnings={warnings} title={title} file={file} />
      ) : (
        <List size="sm">
          {warnings.map((warning, index) => (
            <List.Item key={`${warning.code}-${warning.table ?? ''}-${index}`}>
              <WarningCode code={warning.code} mr="xs" />
              {warning.table ? `${warning.table}: ` : ''}
              {warning.message}
            </List.Item>
          ))}
        </List>
      )}
    </Alert>
  );
}

const codeLabel = (code: string, t: TFunction) =>
  t(`dump.planWarnings.codes.${code}`, { defaultValue: code });

function WarningCode({ code, mr }: { code: string; mr?: string }) {
  const { t } = useTranslation();
  return (
    <Badge size="xs" variant="light" {...NO_CLIP_BADGE} {...(mr ? { mr } : {})}>
      {codeLabel(code, t)}
    </Badge>
  );
}

/** Muchos avisos (uno o más por tabla): búsqueda, filtro por tipo de aviso, páginas y CSV (ADR-016, regla 2). */
function WarningsTable({ warnings, title, file }: { warnings: PlanWarning[]; title: string; file: string }) {
  const { t } = useTranslation();
  const [code, setCode] = useState('');
  const all = warnings.map((warning, index) => ({ ...warning, index }));
  const rows = code ? all.filter((w) => w.code === code) : all;
  const codes = [...new Set(warnings.map((w) => w.code))];
  const headers = [t('dump.planWarnings.kind'), t('dump.preview.table'), t('dump.planWarnings.message')];
  const csvRow = (w: PlanWarning): CsvCell[] => [codeLabel(w.code, t), w.table, w.message];
  const columns: Column<(typeof all)[number]>[] = [
    {
      key: 'code',
      header: headers[0] ?? '',
      nowrap: true,
      sortable: true,
      value: (w) => codeLabel(w.code, t),
      cell: (w) => <WarningCode code={w.code} />,
    },
    {
      key: 'table',
      header: headers[1] ?? '',
      sortable: true,
      searchable: true,
      value: (w) => w.table,
      cell: (w) => w.table,
    },
    {
      key: 'message',
      header: headers[2] ?? '',
      searchable: true,
      value: (w) => w.message,
      cell: (w) => w.message,
    },
  ];
  return (
    <DataTable
      mode="client"
      rows={rows}
      rowKey={(w) => w.index}
      columns={columns}
      label={title}
      searchLabel={t('dump.planWarnings.search')}
      empty={t('table.noMatches')}
      toolbar={
        <>
          {codes.length > 1 && (
            <NativeSelect
              label={t('dump.planWarnings.kind')}
              value={code}
              onChange={(event) => setCode(event.currentTarget.value)}
              data={[
                { value: '', label: t('dump.planWarnings.allKinds', { count: warnings.length }) },
                ...codes.map((value) => ({
                  value,
                  label: `${codeLabel(value, t)} (${warnings.filter((w) => w.code === value).length})`,
                })),
              ]}
            />
          )}
          <CsvButtons
            headers={headers}
            filtered={rows.map(csvRow)}
            all={warnings.map(csvRow)}
            filename={file}
          />
        </>
      }
    />
  );
}

/** Formulario de confirmación, dentro del `Modal`: se desmonta al cerrarlo y no conserva lo escrito. */
function ConfirmDump({
  alias,
  truncate,
  deleting,
  estimated,
  pending,
  error,
  onClose,
  onConfirm,
}: {
  alias: string;
  truncate: boolean;
  deleting: number;
  /** El recuento sale de las estadísticas del motor: se dice como aproximado. */
  estimated: boolean;
  pending: boolean;
  error: unknown;
  onClose: () => void;
  onConfirm: (confirmTruncate: string | null) => void;
}) {
  const { t } = useTranslation();
  const [understood, setUnderstood] = useState(false);
  const [typed, setTyped] = useState('');
  const [word, setWord] = useState('');
  const ready = understood && typed === alias && (!truncate || word === TRUNCATE_WORD);
  return (
    <Stack>
      {error !== null && <ErrorAlert error={error} />}
      <Alert color="red" title={t('dump.apply.cancelTitle')}>
        {t('dump.apply.cancel', { alias })}
      </Alert>
      {truncate && (
        <Alert color="red" title={t('dump.apply.truncateTitle')}>
          {estimated
            ? t('dump.apply.truncateEstimated', { rows: deleting })
            : t('dump.apply.truncate', { count: deleting })}
        </Alert>
      )}
      <Checkbox
        label={t('dump.apply.understand')}
        checked={understood}
        onChange={(event) => setUnderstood(event.currentTarget.checked)}
      />
      <TextInput
        label={t('dump.apply.typeAlias', { alias })}
        value={typed}
        onChange={(event) => setTyped(event.currentTarget.value)}
        autoComplete="off"
      />
      {truncate && (
        <TextInput
          label={t('dump.apply.typeWord', { word: TRUNCATE_WORD })}
          value={word}
          onChange={(event) => setWord(event.currentTarget.value)}
          autoComplete="off"
        />
      )}
      <Group justify="flex-end">
        <Button variant="default" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button
          color="red"
          disabled={!ready}
          loading={pending}
          onClick={() => onConfirm(truncate ? word : null)}
        >
          {t('dump.apply.submit')}
        </Button>
      </Group>
    </Stack>
  );
}

/** Lanzar el volcado de una vista previa (ADR-009): permiso `data.write` + owner, destino no `read_only`. */
function DumpApplyPanel({ run, preview }: { run: RunDetail; preview: DumpPreview }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const connections = useProjectConnections(run.project_id);
  const dumps = usePreviewDumps(run.project_id, run.id);
  const launch = useLaunchRun(run.project_id);
  const [confirming, setConfirming] = useState(false);

  const alias = String(run.params['target_connection']);
  const target = (connections.data ?? []).find((c) => c.alias === alias);
  const allowed = can(me, 'data.write') && run.my_role === 'owner';
  const finished = run.finished_at ? new Date(run.finished_at).getTime() : 0;
  // Referencia de «ahora»: la última consulta del historial (la API comprueba la hora real).
  const stale = dumps.dataUpdatedAt - finished > PREVIEW_MAX_AGE_MS;
  const reason = !allowed
    ? can(me, 'data.write')
      ? t('dump.apply.ownerOnly')
      : t('dump.apply.noPermission')
    : target?.read_only
      ? t('dump.apply.readOnly', { alias })
      : stale
        ? t('dump.apply.stale')
        : null;
  const close = () => {
    setConfirming(false);
    launch.reset();
  };

  return (
    <Stack>
      <Title order={4}>{t('dump.apply.title')}</Title>
      {reason ? (
        <Text size="sm" c="dimmed">
          {reason}
        </Text>
      ) : (
        <Group>
          <Button color="red" onClick={() => setConfirming(true)}>
            {t(preview.truncate_target ? 'dump.apply.openTruncate' : 'dump.apply.open', { alias })}
          </Button>
          <Modal opened={confirming} onClose={close} title={t('dump.apply.confirmTitle')}>
            <ConfirmDump
              alias={alias}
              truncate={preview.truncate_target}
              deleting={rowsToDelete(preview)}
              estimated={preview.tables.some((x) => x.target_rows_estimated)}
              pending={launch.isPending}
              error={confirming && launch.isError ? launch.error : null}
              onClose={close}
              onConfirm={(confirmTruncate) =>
                launch.mutate(
                  {
                    operation: 'dump_apply',
                    params: {
                      preview_run: run.id,
                      confirm: alias,
                      ...(confirmTruncate ? { confirm_truncate: confirmTruncate } : {}),
                    },
                  },
                  { onSuccess: (created) => void navigate(`/runs/${created.id}`) },
                )
              }
            />
          </Modal>
        </Group>
      )}
      {(dumps.data ?? []).length > 0 && (
        <ScrollTable striped withTableBorder label={t('dump.apply.history')}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('runs.createdAt')}</Table.Th>
              <Table.Th>{t('runs.statusLabel')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(dumps.data ?? []).map((d) => (
              <Table.Tr key={d.id}>
                <Table.Td>
                  <Anchor component={Link} to={`/runs/${d.id}`}>
                    {formatDateTime(d.created_at)}
                  </Anchor>
                </Table.Td>
                <Table.Td>
                  <RunStatusBadge status={d.status} />
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </ScrollTable>
      )}
    </Stack>
  );
}

/** Vista previa (modo seco) de un volcado y panel para lanzarlo (Fase 8). */
export function DumpPreviewViewer({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const preview = useDumpPreview(run.id);
  const data = preview.data;
  return (
    <ResultSection
      id="run-dump-preview"
      title={t('dump.preview.title')}
      help={operationTopic('dump_preview')}
      actions={<ExcelBook run={run} content="preview" primary />}
    >
      {preview.isPending && <Loading size="sm" />}
      {preview.isError && <ErrorAlert error={preview.error} />}
      {data && (
        <>
          <Text size="sm">
            {t('dump.preview.route', {
              source: `${String(run.params['source_connection'])} (${data.source_engine})`,
              target: `${String(run.params['target_connection'])} (${data.target_engine})`,
            })}
            {data.truncate_target && (
              <Badge ml="xs" color="red" variant="light">
                {t('dump.preview.truncates')}
              </Badge>
            )}
            {data.read_consistency === 'snapshot' && (
              <Badge ml="xs" variant="light">
                {t('dump.preview.consistent')}
              </Badge>
            )}
          </Text>
          <Text size="sm" c="dimmed">
            {t(
              data.tables.some((x) => x.source_rows_estimated)
                ? 'dump.preview.totalsEstimated'
                : 'dump.preview.totals',
              {
                tables: data.tables.length,
                rows: data.tables.reduce((sum, x) => sum + x.source_rows, 0),
                cycles: data.cycles.length,
              },
            )}
          </Text>
          <ExcelMissing excel={data.excel} />
          <TableFilterSummary filter={data.filter} />
          <Warnings preview={data} />
          {/* Aparte y antes: es lo que el vaciado hace a otras tablas (util_bbdd 9.6.0), no un aviso de tipos. */}
          <PlanWarnings
            warnings={(data.warnings ?? []).filter((w) => w.code === OUTSIDE_CHILDREN)}
            title={t('dump.planWarnings.outsideChildren')}
            file={`volcado_tablas_fuera_${run.id}`}
            color="orange"
          />
          <PlanWarnings
            warnings={(data.warnings ?? []).filter((w) => w.code === UNKNOWN_CHILDREN)}
            title={t('dump.planWarnings.unknownChildren')}
            file={`volcado_tablas_no_visibles_${run.id}`}
            color="orange"
          />
          <PlanWarnings
            warnings={(data.warnings ?? []).filter((w) => w.code.startsWith(CONSISTENT_READ))}
            title={t('dump.planWarnings.consistentRead')}
            file={`volcado_lectura_consistente_${run.id}`}
          />
          <PlanWarnings
            warnings={(data.warnings ?? []).filter(
              (w) =>
                ![OUTSIDE_CHILDREN, UNKNOWN_CHILDREN].includes(w.code) && !w.code.startsWith(CONSISTENT_READ),
            )}
            title={t('dump.planWarnings.title')}
            file={`volcado_avisos_${run.id}`}
          />
          <PreviewTables preview={data} runId={run.id} />
          <DumpApplyPanel run={run} preview={data} />
        </>
      )}
    </ResultSection>
  );
}
