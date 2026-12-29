import {
  Alert,
  Autocomplete,
  Button,
  Card,
  Group,
  Loader,
  NativeSelect,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useMemo, useReducer, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { ScrollTable } from '../../components/ScrollTable';
import { useSchemas, useSchemaTree, useTable } from '../explorer/useExplorer';
import { type Project, useProjectConnections } from '../projects/useProjects';
import { useLaunchRun } from '../runs/useRuns';
import { BulkOptions } from './BulkOptions';
import { bulkOptionsReducer, INITIAL_BULK_OPTIONS } from './bulkOptionsState';
import { type ReadOptions, suggestTarget, useUploadInfo, useUploads } from './useBulk';
import { UploadCard } from './UploadCard';

const NO_TARGET = '';
const OPERATIONS = ['insert', 'update', 'delete'] as const;
/** Primera hoja y separador y codificación detectados. */
const DETECT: ReadOptions = { sheet: null, delimiter: null, encoding: null };

/** Pestaña *Carga* del proyecto (Fase 9): subir ficheros y lanzar la vista previa de una carga (ADR-010). */
export function BulkTab({ project }: { project: Project }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const uploads = useUploads(project.id);
  const connections = useProjectConnections(project.id);
  const launch = useLaunchRun(project.id);
  const [uploadId, setUploadId] = useState('');
  const [alias, setAlias] = useState('');
  const [schema, setSchema] = useState('');
  const [table, setTable] = useState('');
  const [operation, setOperation] = useState<(typeof OPERATIONS)[number]>('insert');
  const [read, setRead] = useState<ReadOptions>(DETECT);
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [options, setOption] = useReducer(bulkOptionsReducer, INITIAL_BULK_OPTIONS);

  // Elegido en la lista o recién subido: la hoja, el separador y la codificación eran del fichero anterior.
  const chooseUpload = (id: string) => {
    setUploadId(id);
    setRead(DETECT);
  };

  const info = useUploadInfo(project.id, uploadId || null, read);
  // Excel: el selector de hoja depende del tipo del fichero, no de que la última lectura fuera bien, y las hojas son
  // las del último `info` correcto de este fichero: así una hoja que falla no impide elegir otra.
  const kind = (uploads.data ?? []).find((u) => u.id === uploadId)?.kind;
  const isExcel = kind === 'xlsx';
  const isParquet = kind === 'parquet';
  const [knownSheets, setKnownSheets] = useState<{ upload: string; sheets: string[] }>({
    upload: '',
    sheets: [],
  });
  const freshSheets = info.data?.sheets;
  if (
    freshSheets &&
    (knownSheets.upload !== uploadId || knownSheets.sheets.join('\0') !== freshSheets.join('\0'))
  ) {
    setKnownSheets({ upload: uploadId, sheets: freshSheets });
  }
  const sheets = knownSheets.upload === uploadId ? knownSheets.sheets : (freshSheets ?? []);
  const emptySheet = Boolean(isExcel && info.data && info.data.columns.length === 0);
  const connection = (connections.data ?? []).find((c) => c.alias === alias);
  const connectionId = connection?.connection_id ?? 0;
  const postgres = connection?.db_type === 'postgresql';
  // Schemas y tablas del destino para elegirlos (catálogo del explorador). Si la conexión no se puede explorar
  // (p. ej. privada de otro miembro), se siguen escribiendo a mano.
  const schemas = useSchemas(connectionId, Boolean(connection));
  const schemaOptions = useMemo(
    () => (schemas.data?.schemas ?? []).filter((s) => !s.system).map((s) => s.name),
    [schemas.data],
  );
  // Columnas de la tabla para los desplegables del mapeo; vacío = el schema de la conexión.
  // Con retardo para no consultar en cada tecla.
  const [lookupSchema] = useDebouncedValue(schema.trim() || (schemas.data?.default ?? ''), 500);
  const [lookupTable] = useDebouncedValue(table.trim(), 500);
  const tree = useSchemaTree(connectionId, connection && lookupSchema ? lookupSchema : null);
  const tableOptions = useMemo(() => (tree.data?.tables ?? []).map((item) => item.name), [tree.data]);
  const detail = useTable(
    connectionId,
    connection && lookupSchema ? lookupSchema : null,
    lookupTable || null,
  );
  const tableColumns = useMemo(() => (detail.data?.columns ?? []).map((c) => c.name), [detail.data]);
  // Columnas de la PK que asigna la BD (identity en el catálogo): aviso temprano; la vista previa es la que manda.
  const autoPk = useMemo(() => {
    const identity = new Set((detail.data?.columns ?? []).filter((c) => c.identity).map((c) => c.name));
    return (detail.data?.primary_key?.columns ?? []).filter((c) => identity.has(c));
  }, [detail.data]);
  const fileColumns = useMemo(() => info.data?.columns ?? [], [info.data]);
  const renamed = info.data?.renamed_columns ?? []; // el servidor numera las que repiten nombre

  // Mapeo efectivo: lo elegido por el usuario o, si no, la propuesta por nombre.
  const mapping = useMemo(
    () =>
      Object.fromEntries(
        fileColumns.map((c) => [
          c,
          overrides[c] ?? (tableColumns.length ? suggestTarget(c, tableColumns) : c),
        ]),
      ),
    [fileColumns, tableColumns, overrides],
  );
  const loadedAutoPk = autoPk.filter((c) => Object.values(mapping).includes(c));
  const setMapping = (column: string, target: string) => setOverrides({ ...overrides, [column]: target });

  const ready = Boolean(uploadId && alias && table.trim() && info.data && info.data.columns.length > 0);
  // Lo que falta para poder lanzar la vista previa (texto bajo el botón deshabilitado), en el orden del formulario.
  const readingFile = Boolean(uploadId) && info.isFetching;
  const readingTable = Boolean(connection && lookupSchema && lookupTable) && detail.isFetching;
  const blockedBy = !uploadId
    ? 'chooseFile'
    : readingFile
      ? 'readingFile'
      : !info.data || info.data.columns.length === 0
        ? 'noFileColumns'
        : !alias
          ? 'chooseConnection'
          : !table.trim()
            ? 'chooseTable'
            : null;
  const submit = () =>
    launch.mutate(
      {
        operation: 'bulk_preview',
        params: {
          upload: uploadId,
          target_connection: alias,
          ...(schema.trim() ? { target_schema: schema.trim() } : {}),
          table: table.trim(),
          operation,
          mapping: Object.fromEntries(Object.entries(mapping).filter(([, target]) => target !== NO_TARGET)),
          ...(read.sheet ? { sheet: read.sheet } : {}),
          ...(read.delimiter ? { delimiter: read.delimiter } : {}),
          ...(read.encoding ? { encoding: read.encoding } : {}),
          on_error: options.isolate ? 'isolate' : 'raise',
          parallel: options.parallel,
          verify_counts: options.verifyCounts,
          timezone_policy: options.utcDates ? 'utc' : 'naive',
          // Solo en un insert; `override_identity` solo en PostgreSQL (GENERATED ALWAYS AS IDENTITY).
          ...(operation === 'insert'
            ? {
                sync_pk_sequences: options.syncPk,
                override_identity: postgres && options.overrideIdentity,
                exclude_autoincrement_pk: options.excludePk,
                // W-15.2; con el plan paralelo desde util_bbdd 9.1.0 (W-06).
                disable_indexes: options.disableIndexes,
              }
            : {}),
        },
      },
      { onSuccess: (run) => void navigate(`/runs/${run.id}`) },
    );

  return (
    <Stack>
      <UploadCard project={project} onUploaded={chooseUpload} />

      <Card withBorder>
        <Stack>
          <Title order={3}>{t('bulk.form.title')}</Title>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <NativeSelect
              label={t('bulk.form.file')}
              value={uploadId}
              onChange={(event) => chooseUpload(event.currentTarget.value)}
              data={[
                { value: '', label: t('bulk.form.chooseFile') },
                ...(uploads.data ?? []).map((u) => ({ value: u.id, label: u.filename })),
              ]}
            />
            <NativeSelect
              label={t('bulk.form.operation')}
              value={operation}
              onChange={(event) => setOperation(event.currentTarget.value as (typeof OPERATIONS)[number])}
              data={OPERATIONS.map((op) => ({ value: op, label: t(`bulk.operations.${op}`) }))}
            />
            <NativeSelect
              label={t('bulk.form.connection')}
              value={alias}
              onChange={(event) => {
                setAlias(event.currentTarget.value);
                setSchema('');
                setTable('');
                setOverrides({});
              }}
              data={[
                { value: '', label: t('bulk.form.chooseConnection') },
                ...(connections.data ?? []).map((c) => ({
                  value: c.alias,
                  label: `${c.alias} · ${c.connection_name}${c.read_only ? ` (${t('bulk.form.readOnly')})` : ''}`,
                })),
              ]}
            />
            <Autocomplete
              label={t('bulk.form.schema')}
              description={schemas.isError ? t('bulk.form.catalogUnavailable') : t('bulk.form.schemaHint')}
              placeholder={schemas.data?.default ?? undefined}
              data={schemaOptions}
              value={schema}
              onChange={(value) => {
                setSchema(value);
                setTable('');
                setOverrides({});
              }}
              rightSection={schemas.isFetching ? <Loading size="xs" /> : null}
            />
            <Autocomplete
              label={t('bulk.form.table')}
              description={
                tree.isError
                  ? t('bulk.form.catalogUnavailable')
                  : tree.data && tableOptions.length === 0
                    ? t('bulk.form.noTables')
                    : undefined
              }
              data={tableOptions}
              value={table}
              onChange={(value) => {
                setTable(value);
                setOverrides({});
              }}
              rightSection={tree.isFetching ? <Loading size="xs" /> : null}
            />
            {isExcel ? (
              <NativeSelect
                label={t('bulk.form.sheet')}
                description={t('bulk.form.sheetHint')}
                value={read.sheet ?? sheets[0] ?? ''}
                onChange={(event) => setRead({ ...read, sheet: event.currentTarget.value || null })}
                data={sheets.map((s) => ({ value: s, label: s }))}
              />
            ) : isParquet ? (
              <Text size="sm" c="dimmed">
                {t('bulk.form.parquetHint')}
              </Text>
            ) : (
              <Stack gap={4}>
                <Group grow>
                  <NativeSelect
                    label={t('bulk.form.delimiter')}
                    value={read.delimiter ?? ''}
                    onChange={(event) => setRead({ ...read, delimiter: event.currentTarget.value || null })}
                    data={[
                      { value: '', label: t('bulk.form.auto', { value: info.data?.delimiter ?? '' }) },
                      { value: ',', label: ',' },
                      { value: ';', label: ';' },
                      { value: '\t', label: t('bulk.form.tab') },
                      { value: '|', label: '|' },
                    ]}
                  />
                  <NativeSelect
                    label={t('bulk.form.encoding')}
                    value={read.encoding ?? ''}
                    onChange={(event) => setRead({ ...read, encoding: event.currentTarget.value || null })}
                    data={[
                      { value: '', label: t('bulk.form.auto', { value: info.data?.encoding ?? '' }) },
                      { value: 'utf-8', label: 'UTF-8' },
                      { value: 'cp1252', label: 'Windows-1252' },
                      { value: 'latin-1', label: 'Latin-1' },
                    ]}
                  />
                </Group>
                <Text size="xs" c="dimmed">
                  {t('bulk.form.readHint')}
                </Text>
              </Stack>
            )}
          </SimpleGrid>
          {info.isError && <ErrorAlert error={info.error} />}
          {emptySheet && (
            <Alert color="yellow" title={t('bulk.form.emptySheetTitle')}>
              {t('bulk.form.emptySheet', { sheet: read.sheet ?? sheets[0] ?? '' })}
            </Alert>
          )}
          {readingFile && (
            <Group gap="xs" role="status">
              <Loader size="xs" />
              <Text size="sm">{t('bulk.form.readingFile')}</Text>
            </Group>
          )}
          {readingTable && (
            <Group gap="xs" role="status">
              <Loader size="xs" />
              <Text size="sm">{t('bulk.form.readingTable')}</Text>
            </Group>
          )}
          {fileColumns.length > 0 && (
            <Stack gap="xs">
              <Title order={4}>{t('bulk.form.mapping')}</Title>
              <Text size="sm" c="dimmed">
                {tableColumns.length ? t('bulk.form.mappingHint') : t('bulk.form.mappingFree')}
                {operation === 'insert' && ` ${t('bulk.form.pkHint')}`}
              </Text>
              {renamed.length > 0 && (
                <Alert color="yellow" title={t('bulk.form.renamedTitle')}>
                  {t('bulk.form.renamed', { columns: renamed.join(', ') })}
                </Alert>
              )}
              <ScrollTable withTableBorder label={t('bulk.form.mapping')}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t('bulk.form.fileColumn')}</Table.Th>
                    <Table.Th>{t('bulk.form.example')}</Table.Th>
                    <Table.Th>{t('bulk.form.tableColumn')}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {fileColumns.map((column, index) => (
                    <Table.Tr key={column}>
                      <Table.Td>{column}</Table.Td>
                      <Table.Td>{info.data?.sample[0]?.[index] ?? ''}</Table.Td>
                      <Table.Td>
                        {tableColumns.length ? (
                          <NativeSelect
                            aria-label={t('bulk.form.targetFor', { column })}
                            value={mapping[column] ?? NO_TARGET}
                            onChange={(event) => setMapping(column, event.currentTarget.value)}
                            data={[
                              { value: NO_TARGET, label: t('bulk.form.skip') },
                              ...tableColumns.map((c) => ({ value: c, label: c })),
                            ]}
                          />
                        ) : (
                          <TextInput
                            aria-label={t('bulk.form.targetFor', { column })}
                            value={mapping[column] ?? ''}
                            onChange={(event) => setMapping(column, event.currentTarget.value)}
                          />
                        )}
                        {autoPk.includes(mapping[column] ?? '') && (
                          <Text size="xs" c="dimmed">
                            {t('bulk.form.autoPkMark')}
                          </Text>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </ScrollTable>
              {operation === 'insert' && !options.excludePk && loadedAutoPk.length > 0 && (
                <Alert color="yellow" title={t('bulk.form.autoPkLoadedTitle')}>
                  {t('bulk.form.autoPkLoaded', { columns: loadedAutoPk.join(', ') })}
                </Alert>
              )}
            </Stack>
          )}
          <BulkOptions
            options={options}
            onChange={setOption}
            insert={operation === 'insert'}
            postgres={postgres}
          />
          {launch.isError && <ErrorAlert error={launch.error} />}
          <Stack gap={4} align="flex-end">
            <Button disabled={!ready} loading={launch.isPending} onClick={submit}>
              {t('bulk.form.preview')}
            </Button>
            {!ready && blockedBy && (
              <Text size="xs" c="dimmed" role="status">
                {t(`bulk.form.blockedBy.${blockedBy}`)}
              </Text>
            )}
          </Stack>
        </Stack>
      </Card>
    </Stack>
  );
}
