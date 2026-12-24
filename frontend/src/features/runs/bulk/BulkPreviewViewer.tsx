import {
  Alert,
  Button,
  Checkbox,
  Group,
  List,
  Loader,
  type MantineColor,
  Modal,
  NumberInput,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { can, useMe } from '../../auth/useAuth';
import { type BulkPreview, useBulkPreview } from '../../bulk/useBulk';
import { useProjectConnections } from '../../projects/useProjects';
import { SqlBlock } from '../migrate/SqlBlock';
import { type RunDetail, useArtifactText, useLaunchRun } from '../useRuns';
import { ResultSection } from '../results/ResultSection';
import { Stat } from '../results/StatTiles';
import { operationTopic } from '../../../help/helpMap';

/** Antigüedad máxima de la vista previa que permite cargar (la API lo vuelve a comprobar). */
const PREVIEW_MAX_AGE_MS = 60 * 60 * 1000;
const SQL_LINES = 200;

/**
 * Avisos de rendimiento que conoce la interfaz (`performance_hints`, 2.14.0; estrategia del UPDATE, 2.15.0) y su
 * color; los demás se ignoran.
 */
const HINT_COLORS: Readonly<Record<string, MantineColor>> = {
  sqlserver_pymssql: 'yellow',
  parallel_available: 'blue',
  update_row_by_row: 'yellow',
  update_privilege_unverified: 'blue',
  update_openjson_unavailable: 'yellow',
  // «Desactivar índices» (2.15.0): coste propio de cada motor, o por qué no cambia nada.
  indexes_postgresql: 'yellow',
  indexes_sqlserver: 'yellow',
  indexes_oracle: 'yellow',
  indexes_no_effect: 'blue',
  indexes_none: 'blue',
  // «Comprobar el recuento del destino» (3.1.0): el recuento de la vista previa fue lento.
  target_count_slow: 'blue',
};

/**
 * Si la carga irá en una sola transacción (`ParallelPlan.atomic`, G36). Las vistas previas anteriores a la 1.5.0 no lo
 * guardan: entonces, atómica con un solo hilo (la API aplica la misma regla).
 */
function planAtomic(preview: BulkPreview): boolean {
  const { atomic, workers } = preview.parallel;
  return typeof atomic === 'boolean' ? atomic : workers <= 1;
}

function ConfirmBulk({
  preview,
  alias,
  opened,
  pending,
  error,
  onClose,
  onConfirm,
}: {
  preview: BulkPreview;
  alias: string;
  opened: boolean;
  pending: boolean;
  error: unknown;
  onClose: () => void;
  onConfirm: (rows: number | null, nonAtomic: boolean, indexDdl: boolean) => void;
}) {
  const { t } = useTranslation();
  const [understood, setUnderstood] = useState(false);
  const [typed, setTyped] = useState('');
  const [rows, setRows] = useState<number | string>('');
  const [nonAtomic, setNonAtomic] = useState(false);
  const [indexDdl, setIndexDdl] = useState(false);
  const counted = preview.operation !== 'insert';
  const notAtomic = !planAtomic(preview);
  const disablesIndexes = preview.disable_indexes ?? false;
  const ready =
    understood &&
    typed === alias &&
    (!counted || Number(rows) === preview.matches) &&
    (!notAtomic || nonAtomic) &&
    (!disablesIndexes || indexDdl);
  return (
    <Modal opened={opened} onClose={onClose} title={t('bulk.apply.confirmTitle')}>
      <Stack>
        {error !== null && <ErrorAlert error={error} />}
        <Alert
          color="red"
          title={t(`bulk.apply.warning.${preview.operation}`, { count: preview.matches ?? 0 })}
        >
          {t('bulk.apply.cancel', { alias })}
        </Alert>
        <Checkbox
          label={t('bulk.apply.understand')}
          checked={understood}
          onChange={(event) => setUnderstood(event.currentTarget.checked)}
        />
        {notAtomic && (
          <Checkbox
            label={t('bulk.apply.nonAtomic', { workers: preview.parallel.workers })}
            checked={nonAtomic}
            onChange={(event) => setNonAtomic(event.currentTarget.checked)}
          />
        )}
        {disablesIndexes && (
          <Checkbox
            label={t('bulk.apply.indexDdl')}
            checked={indexDdl}
            onChange={(event) => setIndexDdl(event.currentTarget.checked)}
          />
        )}
        <TextInput
          label={t('bulk.apply.typeAlias', { alias })}
          value={typed}
          onChange={(event) => setTyped(event.currentTarget.value)}
          autoComplete="off"
        />
        {counted && (
          <NumberInput
            label={t('bulk.apply.typeRows')}
            value={rows}
            onChange={setRows}
            min={0}
            allowDecimal={false}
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
            onClick={() => onConfirm(counted ? Number(rows) : null, nonAtomic, indexDdl)}
          >
            {t('bulk.apply.submit')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

function ApplyPanel({ run, preview }: { run: RunDetail; preview: BulkPreview }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const connections = useProjectConnections(run.project_id);
  const launch = useLaunchRun(run.project_id);
  const [confirming, setConfirming] = useState(false);
  const alias = String(run.params['target_connection']);
  const target = (connections.data ?? []).find((c) => c.alias === alias);
  const allowed = can(me, 'data.write') && run.my_role === 'owner';
  const finished = run.finished_at ? new Date(run.finished_at).getTime() : 0;
  const stale = connections.dataUpdatedAt - finished > PREVIEW_MAX_AGE_MS;
  const reason = preview.errors.length
    ? t('bulk.apply.hasErrors')
    : !allowed
      ? can(me, 'data.write')
        ? t('bulk.apply.ownerOnly')
        : t('bulk.apply.noPermission')
      : target?.read_only
        ? t('bulk.apply.readOnly', { alias })
        : stale
          ? t('bulk.apply.stale')
          : null;

  return (
    <Stack>
      <Title order={4}>{t('bulk.apply.title')}</Title>
      {reason ? (
        <Text size="sm" c="dimmed">
          {reason}
        </Text>
      ) : (
        <Group>
          <Button color="red" onClick={() => setConfirming(true)}>
            {t(`bulk.apply.open.${preview.operation}`, { alias })}
          </Button>
          <ConfirmBulk
            preview={preview}
            alias={alias}
            opened={confirming}
            pending={launch.isPending}
            error={confirming && launch.isError ? launch.error : null}
            onClose={() => {
              setConfirming(false);
              launch.reset();
            }}
            onConfirm={(rows, nonAtomic, indexDdl) =>
              launch.mutate(
                {
                  operation: 'bulk_apply',
                  params: {
                    preview_run: run.id,
                    confirm: alias,
                    ...(rows !== null ? { confirm_rows: rows } : {}),
                    ...(nonAtomic ? { accept_non_atomic: true } : {}),
                    ...(indexDdl ? { accept_index_ddl: true } : {}),
                  },
                },
                { onSuccess: (created) => void navigate(`/runs/${created.id}`) },
              )
            }
          />
        </Group>
      )}
    </Stack>
  );
}

function GeneratedSql({ run, file }: { run: RunDetail; file: string }) {
  const { t } = useTranslation();
  const artifact = run.artifacts.find((a) => a.path === `outputs/${file}`) ?? null;
  const text = useArtifactText(run.id, artifact);
  if (!artifact) return null;
  if (text.isPending) return <Loader size="sm" aria-label={t('common.loading')} />;
  if (text.isError) return <Text c="dimmed">{t('bulk.preview.sqlTooBig')}</Text>;
  const lines = text.data.split('\n');
  return (
    <Stack gap={4}>
      <SqlBlock code={lines.slice(0, SQL_LINES).join('\n')} label={t('bulk.preview.sql')} />
      {lines.length > SQL_LINES && (
        <Text size="xs" c="dimmed">
          {t('bulk.preview.sqlMore', { count: lines.length - SQL_LINES })}
        </Text>
      )}
    </Stack>
  );
}

/** Vista previa (modo seco) de una carga bulk y panel para ejecutarla (Fase 9, ADR-010). */
/**
 * Ids de un insert según la vista previa (manda sobre el aviso del formulario): el fichero trae la PK que asigna la BD
 * y se insertará tal cual; se excluye y la asigna la BD; o se pidió excluir y util_bbdd no la ve autoincremental.
 */
function AutoPkNotice({ data, exclude }: { data: BulkPreview; exclude: boolean }) {
  const { t } = useTranslation();
  const loaded = new Set(Object.values(data.mapping));
  const autoLoaded = (data.autoincrement_pk ?? []).filter((c) => loaded.has(c));
  if (autoLoaded.length > 0) {
    return exclude ? (
      <Alert color="blue" title={t('bulk.preview.idsByDbTitle')}>
        {t('bulk.preview.idsByDb', { columns: autoLoaded.join(', ') })}
      </Alert>
    ) : (
      <Alert color="yellow" title={t('bulk.preview.idsFromFileTitle')}>
        {t('bulk.preview.idsFromFile', { columns: autoLoaded.join(', ') })}
      </Alert>
    );
  }
  const pkLoaded = data.primary_key.filter((c) => loaded.has(c));
  if (exclude && pkLoaded.length > 0) {
    return (
      <Alert color="yellow" title={t('bulk.preview.excludeNoEffectTitle')}>
        {t('bulk.preview.excludeNoEffect', { columns: pkLoaded.join(', ') })}
      </Alert>
    );
  }
  return null;
}

export function BulkPreviewViewer({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const preview = useBulkPreview(run.id);
  const data = preview.data;
  return (
    <ResultSection
      id="run-bulk-preview"
      title={t('bulk.preview.title')}
      help={operationTopic('bulk_preview')}
    >
      {preview.isPending && <Loader size="sm" aria-label={t('common.loading')} />}
      {preview.isError && <ErrorAlert error={preview.error} />}
      {data && (
        <>
          <Text size="sm" style={{ overflowWrap: 'anywhere' }}>
            {t('bulk.preview.route', {
              operation: t(`bulk.operations.${data.operation}`),
              file: data.upload_filename ?? '',
              table: data.schema ? `${data.schema}.${data.table}` : data.table,
              target: String(run.params['target_connection']),
            })}
          </Text>
          <SimpleGrid cols={{ base: 2, sm: 4 }}>
            <Stat label={t('bulk.preview.rows')} value={data.rows} />
            <Stat
              label={t('bulk.preview.targetRows')}
              value={data.target_rows ?? t('bulk.preview.targetRowsNotCounted')}
            />
            <Stat
              label={t(`bulk.preview.matches.${data.operation}`)}
              value={data.matches === null || data.matches === undefined ? '—' : data.matches}
            />
            <Stat label={t('bulk.preview.workers')} value={data.parallel.workers} />
          </SimpleGrid>
          {data.errors.length > 0 && (
            <Alert color="red" title={t('bulk.preview.errorsTitle')}>
              <List size="sm">
                {data.errors.map((e) => (
                  <List.Item key={e}>{e}</List.Item>
                ))}
              </List>
            </Alert>
          )}
          {(data.unconvertible ?? []).length > 0 && (
            <Alert color="orange" title={t('bulk.preview.unconvertibleTitle')}>
              <Text size="sm">{t('bulk.preview.unconvertible')}</Text>
              <List size="sm">
                {(data.unconvertible ?? []).map(({ column, rows }) => (
                  <List.Item key={column}>
                    {t('bulk.preview.unconvertibleColumn', { column, count: rows })}
                  </List.Item>
                ))}
              </List>
            </Alert>
          )}
          {(data.timezone_dropped ?? []).length > 0 && (
            <Alert color="yellow" title={t('bulk.preview.timezoneTitle')}>
              {t('bulk.preview.timezone', { columns: (data.timezone_dropped ?? []).join(', ') })}
            </Alert>
          )}
          {data.operation === 'insert' && (
            <AutoPkNotice data={data} exclude={run.params['exclude_autoincrement_pk'] === true} />
          )}
          {data.errors.length === 0 && (data.identity_always ?? []).length > 0 && (
            <Alert color="blue" title={t('bulk.preview.identityKeptTitle')}>
              {t('bulk.preview.identityKept', { columns: (data.identity_always ?? []).join(', ') })}
            </Alert>
          )}
          {data.ignored_columns && data.ignored_columns.length > 0 && (
            <Text size="sm" c="dimmed" style={{ overflowWrap: 'anywhere' }}>
              {t('bulk.preview.ignored', { columns: data.ignored_columns.join(', ') })}
            </Text>
          )}
          {data.parallel.workers > 1 && (
            <Alert color="yellow" title={t('bulk.preview.parallelTitle', { workers: data.parallel.workers })}>
              {(data.parallel.reasons ?? []).join(' · ')}
            </Alert>
          )}
          {data.memory_warning && (
            <Alert color="yellow" title={t('bulk.preview.memoryTitle')}>
              {t('bulk.preview.memory')}
            </Alert>
          )}
          {(data.performance_hints ?? [])
            .filter((hint) => Object.hasOwn(HINT_COLORS, hint.code))
            .map((hint) => (
              <Alert
                key={hint.code}
                color={HINT_COLORS[hint.code] ?? 'blue'}
                title={t(`bulk.preview.hints.${hint.code}.title`, hint.params)}
              >
                {t(`bulk.preview.hints.${hint.code}.text`, hint.params)}
              </Alert>
            ))}
          {/* La tarjeta recorta lo que no cabe: la tabla se desplaza, también con el teclado (WCAG 2.1.1). */}
          <Table.ScrollContainer
            minWidth={0}
            scrollAreaProps={{
              viewportProps: { tabIndex: 0, role: 'region', 'aria-label': t('bulk.preview.sample') },
            }}
          >
            <Table striped withTableBorder aria-label={t('bulk.preview.sample')}>
              <Table.Thead>
                <Table.Tr>
                  {data.columns.map((c) => (
                    <Table.Th key={c}>{c}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.sample.map((row, index) => (
                  <Table.Tr key={index}>
                    {row.map((value, column) => (
                      <Table.Td key={column}>{value ?? '—'}</Table.Td>
                    ))}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          {data.sql_file && data.sql_sample_rows != null && (
            <Text size="sm" c="dimmed">
              {t('bulk.preview.sqlSample', { sample: data.sql_sample_rows, rows: data.rows })}
            </Text>
          )}
          {data.sql_file && <GeneratedSql run={run} file={data.sql_file} />}
          <ApplyPanel run={run} preview={data} />
        </>
      )}
    </ResultSection>
  );
}
