import {
  Anchor,
  Button,
  Card,
  Center,
  Box,
  Checkbox,
  Group,
  NativeSelect,
  NavLink,
  ScrollArea,
  Stack,
  Tabs,
  Text,
  TextInput,
} from '@mantine/core';
import { useMediaQuery } from '@mantine/hooks';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { PageTitle } from '../../components/PageTitle';
import { PageError } from '../../components/PageError';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { formatDateTime } from '../../components/format';
import { NameList } from '../../components/NameList';
import { useConnection } from '../connections/useConnections';
import { NamedQueriesPanel } from './NamedQueriesPanel';
import { ObjectDetail, type SelectedObject } from './ObjectDetail';
import { useRefreshSchema, useSchemas, useSchemaTree } from './useExplorer';

/** Alto mínimo de la vista en escritorio y margen inferior (el `padding` del `AppShell`). */
const MIN_HEIGHT = 480;
const BOTTOM = 16;
/** Breakpoint `md` de Mantine: por encima, árbol y ficha en dos columnas con el alto de la ventana. */
const DESKTOP = '(min-width: 62em)';
const MOBILE_TREE = 360;
const KINDS = ['table', 'view', 'routine'] as const;
/** Nombres por página de cada grupo: con los tres abiertos no se pasa de 100 (ADR-016, regla 2). */
const GROUP_PAGE = 30;
const objectName = (item: { name: string }) => item.name;

/**
 * Alto disponible desde el contenedor hasta el final de la ventana (en escritorio); se recalcula al redimensionar.
 * Ref de callback: el contenedor aparece después del cargador de schemas, y hay que medir cuando ya existe.
 */
function useFillHeight(enabled: boolean) {
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  const [height, setHeight] = useState<number>(MIN_HEIGHT);
  useEffect(() => {
    if (!enabled || node === null) return undefined;
    const update = () => {
      const top = node.getBoundingClientRect().top + window.scrollY;
      setHeight(Math.max(MIN_HEIGHT, Math.floor(window.innerHeight - top - BOTTOM)));
    };
    const frame = requestAnimationFrame(update);
    window.addEventListener('resize', update);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('resize', update);
    };
  }, [enabled, node]);
  return [setNode, height] as const;
}

function MetadataPanel({ connectionId }: { connectionId: number }) {
  const { t } = useTranslation();
  const desktop = useMediaQuery(DESKTOP) ?? false;
  const [layoutRef, layoutHeight] = useFillHeight(desktop);
  const schemas = useSchemas(connectionId);
  const [showSystem, setShowSystem] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<SelectedObject | null>(null);
  const [open, setOpen] = useState({ table: true, view: false, routine: false });
  const schema = chosen ?? schemas.data?.default ?? schemas.data?.schemas[0]?.name ?? null;
  const tree = useSchemaTree(connectionId, schema);
  const refresh = useRefreshSchema(connectionId);

  const visibleSchemas = (schemas.data?.schemas ?? []).filter(
    (s) => showSystem || !s.system || s.name === schema,
  );
  const groups = useMemo(() => {
    const term = filter.trim().toLowerCase();
    const match = (name: string) => !term || name.toLowerCase().includes(term);
    return {
      table: (tree.data?.tables ?? []).filter((o) => match(o.name)),
      view: (tree.data?.views ?? []).filter((o) => match(o.name)),
      routine: (tree.data?.routines ?? []).filter((o) => match(o.name)),
    };
  }, [tree.data, filter]);

  if (schemas.isPending) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  if (schemas.isError) return <ErrorAlert error={schemas.error} />;

  return (
    <Box
      ref={layoutRef}
      data-testid="explorer-layout"
      style={
        desktop
          ? {
              display: 'grid',
              gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 2fr)',
              gap: 'var(--mantine-spacing-md)',
              height: layoutHeight,
            }
          : { display: 'flex', flexDirection: 'column', gap: 'var(--mantine-spacing-md)' }
      }
    >
      <Stack gap="xs" style={{ minHeight: 0 }}>
        <NativeSelect
          label={t('explorer.schema')}
          data={visibleSchemas.map((s) => ({
            value: s.name,
            label: s.system ? `${s.name} (${t('explorer.system')})` : s.name,
          }))}
          value={schema ?? ''}
          onChange={(event) => {
            setChosen(event.currentTarget.value);
            setSelected(null);
          }}
        />
        <Checkbox
          label={t('explorer.showSystem')}
          checked={showSystem}
          onChange={(event) => setShowSystem(event.currentTarget.checked)}
        />
        <TextInput
          label={t('explorer.filter')}
          value={filter}
          onChange={(event) => setFilter(event.currentTarget.value)}
        />
        <Group justify="space-between">
          <Text size="xs" c="dimmed">
            {tree.data ? t('explorer.fetchedAt', { date: formatDateTime(tree.data.fetched_at) }) : ''}
          </Text>
          <Button
            size="xs"
            variant="light"
            loading={refresh.isPending || tree.isFetching}
            disabled={!schema}
            onClick={() => schema && refresh.mutate(schema)}
          >
            {t('explorer.refresh')}
          </Button>
        </Group>
        {tree.isPending && schema && <Loading size="sm" />}
        {tree.isError && <ErrorAlert error={tree.error} />}
        {tree.data && (
          <ScrollArea
            h={desktop ? undefined : MOBILE_TREE}
            style={desktop ? { flex: 1, minHeight: 0 } : undefined}
            type="auto"
          >
            <nav aria-label={t('explorer.objects')}>
              {KINDS.map((kind) => (
                <NavLink
                  key={kind}
                  component="button"
                  type="button"
                  label={t(`explorer.groups.${kind}`, { count: groups[kind].length })}
                  opened={open[kind]}
                  onChange={(opened) => setOpen((all) => ({ ...all, [kind]: opened }))}
                  aria-expanded={open[kind]}
                  childrenOffset={12}
                >
                  {/* Un grupo cerrado no pinta su lista. */}
                  <Box py={4}>
                    {open[kind] && (
                      <NameList
                        key={schema}
                        items={groups[kind]}
                        itemKey={objectName}
                        itemLabel={objectName}
                        label={t(`explorer.lists.${kind}`)}
                        query={filter}
                        pageSize={GROUP_PAGE}
                        selectedKey={selected?.kind === kind ? selected.name : undefined}
                        onSelect={(item) => setSelected({ kind, name: item.name })}
                      />
                    )}
                  </Box>
                </NavLink>
              ))}
            </nav>
          </ScrollArea>
        )}
      </Stack>
      <Card
        withBorder
        style={{
          minHeight: 0,
          display: 'flex',
          flexDirection: 'column',
          height: desktop ? undefined : '70dvh',
        }}
      >
        {selected && schema ? (
          <ObjectDetail
            connectionId={connectionId}
            schema={schema}
            object={selected}
            onOpenTable={(table) => setSelected({ kind: 'table', name: table })}
          />
        ) : (
          <Text c="dimmed">{t('explorer.chooseObject')}</Text>
        )}
      </Card>
    </Box>
  );
}

export function ExplorerPage() {
  const { t } = useTranslation();
  const connectionId = Number(useParams().connectionId);
  const connection = useConnection(connectionId);
  const [tab, setTab] = useState<string | null>('metadata');

  if (connection.isError) return <PageError title={t('connections.unavailable')} error={connection.error} />;

  return (
    <Stack>
      <Stack gap={2}>
        <PageTitle>{t('explorer.title', { name: connection.data?.name ?? '…' })}</PageTitle>
        <Anchor component={Link} to={`/connections/${connectionId}`} size="sm">
          {t('explorer.backToConnection')}
        </Anchor>
      </Stack>
      <Tabs value={tab} onChange={setTab} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="metadata">{t('explorer.tabs.metadata')}</Tabs.Tab>
          <Tabs.Tab value="queries">{t('explorer.tabs.queries')}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="metadata" pt="md">
          <MetadataPanel connectionId={connectionId} />
        </Tabs.Panel>
        <Tabs.Panel value="queries" pt="md">
          <NamedQueriesPanel connectionId={connectionId} />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
