import { Anchor, Button, Card, Group, List, Text, ThemeIcon, Title } from '@mantine/core';
import { IconCheck, IconCircleDashed } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { api, unwrap } from '../api/client';
import { guardFocus } from '../components/focus';
import { useHelp } from './helpContext';

/** Preferencia de este navegador: la tarjeta se ocultó a mano. */
const HIDDEN_KEY = 'ubw.home.gettingStarted';

function readHidden(): boolean {
  try {
    return window.localStorage.getItem(HIDDEN_KEY) === 'hidden';
  } catch {
    return false;
  }
}

/** Cuántos elementos hay (la API pagina: `limit=1` y se lee `total`). */
function useCount(key: string, fetcher: () => Promise<{ total: number }>) {
  return useQuery({ queryKey: ['getting-started', key], queryFn: fetcher, select: (data) => data.total });
}

/**
 * «Primeros pasos» en la página de inicio (H5): conexión → proyecto → ejecución → resultado, marcados según lo que ya
 * existe. Se oculta al completarlos o con «Ocultar» (recordado en este navegador).
 */
export function GettingStarted() {
  const { t } = useTranslation();
  const { openHelp } = useHelp();
  const [hidden, setHidden] = useState(readHidden);
  const connections = useCount('connections', async () =>
    unwrap(await api.GET('/api/v1/connections', { params: { query: { limit: 1 } } })),
  );
  const projects = useCount('projects', async () =>
    unwrap(await api.GET('/api/v1/projects', { params: { query: { limit: 1 } } })),
  );
  const runs = useCount('runs', async () =>
    unwrap(await api.GET('/api/v1/runs', { params: { query: { limit: 1 } } })),
  );
  const succeeded = useCount('succeeded', async () =>
    unwrap(await api.GET('/api/v1/runs', { params: { query: { limit: 1, status: 'succeeded' } } })),
  );

  const steps = [
    { key: 'connection', done: (connections.data ?? 0) > 0, to: '/connections/new' },
    { key: 'project', done: (projects.data ?? 0) > 0, to: '/projects' },
    { key: 'run', done: (runs.data ?? 0) > 0, to: '/projects' },
    { key: 'result', done: (succeeded.data ?? 0) > 0, to: '/runs' },
  ] as const;
  const loading = [connections, projects, runs, succeeded].some((q) => q.isPending);
  const allDone = steps.every((s) => s.done);
  if (hidden || loading || allDone) return null;

  const hide = () => {
    guardFocus();
    try {
      window.localStorage.setItem(HIDDEN_KEY, 'hidden');
    } catch {
      // sin almacenamiento (modo privado): se oculta solo en esta visita
    }
    setHidden(true);
  };

  return (
    <Card withBorder component="section" aria-labelledby="getting-started-title">
      <Group justify="space-between" mb="xs">
        <Title order={3} id="getting-started-title">
          {t('help.start.title')}
        </Title>
        <Button size="compact-xs" variant="subtle" onClick={hide}>
          {t('help.start.hide')}
        </Button>
      </Group>
      <Text size="sm" c="dimmed" mb="sm">
        {t('help.start.intro')}
      </Text>
      <List spacing="xs" center>
        {steps.map((step, index) => (
          <List.Item
            key={step.key}
            icon={
              <ThemeIcon color={step.done ? 'teal' : 'gray'} variant="light" size={22} radius="xl">
                {step.done ? <IconCheck size={14} aria-hidden /> : <IconCircleDashed size={14} aria-hidden />}
              </ThemeIcon>
            }
          >
            <Text size="sm" component="span" td={step.done ? 'line-through' : undefined}>
              {index + 1}. {t(`help.start.steps.${step.key}`)}
            </Text>{' '}
            <Text size="xs" c="dimmed" component="span">
              ({t(step.done ? 'help.start.done' : 'help.start.pending')})
            </Text>
            {!step.done && (
              <>
                {' · '}
                <Anchor component={Link} to={step.to} size="sm">
                  {t(`help.start.go.${step.key}`)}
                </Anchor>
              </>
            )}
          </List.Item>
        ))}
      </List>
      <Group mt="sm">
        <Anchor
          component="button"
          type="button"
          size="sm"

          onClick={() => openHelp({ page: 'inicio', anchor: 'pasos' })}
        >
          {t('help.start.more')}
        </Anchor>
      </Group>
    </Card>
  );
}
