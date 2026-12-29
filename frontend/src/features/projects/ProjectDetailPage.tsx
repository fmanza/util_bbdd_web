import { Badge, Center, Group, Stack, Tabs, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { useParams, useSearchParams } from 'react-router';

import { PageTitle } from '../../components/PageTitle';
import { PageError } from '../../components/PageError';
import { Loading } from '../../components/Loading';
import { useScreenHelp } from '../../help/helpContext';
import { PROJECT_TAB_HELP } from '../../help/helpMap';
import { BulkTab } from '../bulk/BulkTab';
import { SqlConsole } from '../explorer/SqlConsole';
import { PresetsTab } from '../presets/PresetsTab';
import { TemplatesPanel } from '../templates/TemplatesPanel';
import { PROJECT_TABS, type ProjectTab as Tab } from './detailTabs';
import { ConnectionsTab, MembersTab, RunsTab, SettingsTab } from './ProjectTabs';
import { canRole, useProject } from './useProjects';

export function ProjectDetailPage() {
  const { t } = useTranslation();
  const id = Number(useParams().projectId);
  const [searchParams, setSearchParams] = useSearchParams();
  const { data: project, isPending, isError, error } = useProject(id);

  // Antes de los `return` tempranos (regla de los hooks): mientras carga, sin rol, la pestaña es la de ejecuciones.
  const owner = project !== undefined && canRole(project.my_role, 'owner');
  const editor = project !== undefined && canRole(project.my_role, 'editor');
  const requested = searchParams.get('tab') as Tab | null;
  const tab: Tab =
    requested &&
    PROJECT_TABS.includes(requested) &&
    (requested !== 'settings' || owner) &&
    ((requested !== 'sql' && requested !== 'bulk') || editor)
      ? requested
      : 'runs';
  useScreenHelp(PROJECT_TAB_HELP[tab] ?? null);

  if (isPending) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  if (isError) {
    return <PageError title={t('projects.unavailable')} error={error} />;
  }

  return (
    <Stack>
      <Stack gap={4}>
        <Group gap="xs">
          <PageTitle>{project.name}</PageTitle>
          <Badge variant="light">{t(`projects.roles.${project.my_role}`)}</Badge>
        </Group>
        {project.description && <Text c="dimmed">{project.description}</Text>}
      </Stack>
      <Tabs
        value={tab}
        onChange={(next) => setSearchParams(next && next !== 'runs' ? { tab: next } : {}, { replace: true })}
      >
        <Tabs.List>
          <Tabs.Tab value="runs">{t('projects.tabs.runs')}</Tabs.Tab>
          <Tabs.Tab value="presets">{t('projects.tabs.presets')}</Tabs.Tab>
          <Tabs.Tab value="connections">{t('projects.tabs.connections')}</Tabs.Tab>
          <Tabs.Tab value="members">{t('projects.tabs.members')}</Tabs.Tab>
          <Tabs.Tab value="templates">{t('projects.tabs.templates')}</Tabs.Tab>
          {editor && <Tabs.Tab value="sql">{t('projects.tabs.sql')}</Tabs.Tab>}
          {editor && <Tabs.Tab value="bulk">{t('projects.tabs.bulk')}</Tabs.Tab>}
          {owner && <Tabs.Tab value="settings">{t('projects.tabs.settings')}</Tabs.Tab>}
        </Tabs.List>
        <Tabs.Panel value="runs" pt="md">
          <RunsTab project={project} />
        </Tabs.Panel>
        <Tabs.Panel value="presets" pt="md">
          {/* Solo al abrir la pestaña, como las plantillas. */}
          {tab === 'presets' && <PresetsTab project={project} />}
        </Tabs.Panel>
        <Tabs.Panel value="connections" pt="md">
          <ConnectionsTab project={project} />
        </Tabs.Panel>
        <Tabs.Panel value="members" pt="md">
          <MembersTab project={project} />
        </Tabs.Panel>
        <Tabs.Panel value="templates" pt="md">
          {/* Solo al abrir la pestaña: evita pedir las plantillas en cada visita al proyecto. */}
          {tab === 'templates' && (
            <TemplatesPanel scope={{ kind: 'project', projectId: project.id }} canEdit={editor} />
          )}
        </Tabs.Panel>
        {editor && (
          <Tabs.Panel value="sql" pt="md">
            <SqlConsole projectId={project.id} />
          </Tabs.Panel>
        )}
        {editor && (
          <Tabs.Panel value="bulk" pt="md">
            <BulkTab project={project} />
          </Tabs.Panel>
        )}
        {owner && (
          <Tabs.Panel value="settings" pt="md">
            <SettingsTab project={project} />
          </Tabs.Panel>
        )}
      </Tabs>
    </Stack>
  );
}
