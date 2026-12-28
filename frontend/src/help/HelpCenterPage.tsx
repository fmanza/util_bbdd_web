import {
  Anchor,
  Button,
  Card,
  Grid,
  Group,
  NavLink,
  Radio,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { IconCompass } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';

import { PageTitle } from '../components/PageTitle';
import { HelpContent } from './HelpContent';
import type { HelpTopic } from './helpMap';
import { searchHelp } from './helpSearch';
import { HELP_GROUPS, HELP_PAGES, helpLang, helpSections, helpTitle, loadHelpPage } from './pages';

/** Objetivo del asistente → página de ayuda de la operación. */
const GOALS = [
  ['explore', 'explorador'],
  ['document', 'documentacion'],
  ['graph', 'grafo'],
  ['compare', 'comparacion'],
  ['migrate', 'migracion'],
  ['dump', 'volcado'],
  ['load', 'carga'],
] as const;
const FINDER = 'asistente';

/** Todas las páginas del idioma, con su título y sus secciones (índice y buscador). */
function useAllPages() {
  const { i18n } = useTranslation();
  const lang = helpLang(i18n.language);
  return useQuery({
    queryKey: ['help', lang, 'all'],
    queryFn: async () =>
      Promise.all(
        HELP_PAGES.map(async (page) => {
          const markdown = await loadHelpPage(lang, page.slug);
          return { ...page, title: helpTitle(markdown), sections: helpSections(markdown) };
        }),
      ),
    staleTime: Infinity,
  });
}

/** «¿Qué operación necesito?» (H2): una pregunta, la operación que conviene y su ayuda. */
function OperationFinder({ onOpen }: { onOpen: (topic: HelpTopic) => void }) {
  const { t } = useTranslation();
  const [goal, setGoal] = useState<string | null>(null);
  const page = GOALS.find(([key]) => key === goal)?.[1];
  return (
    <Stack>
      <Title order={2}>{t('help.finder.title')}</Title>
      <Radio.Group label={t('help.finder.question')} value={goal} onChange={setGoal}>
        <Stack gap="xs" mt="xs">
          {GOALS.map(([key]) => (
            <Radio key={key} value={key} label={t(`help.finder.goals.${key}.label`)} />
          ))}
        </Stack>
      </Radio.Group>
      {goal && page && (
        <Card withBorder aria-live="polite">
          <Stack gap="xs">
            <Text fw={600}>{t(`help.finder.goals.${goal}.operation`)}</Text>
            <Text size="sm">{t(`help.finder.goals.${goal}.result`)}</Text>
            <Group gap="xs">
              <Button size="xs" onClick={() => onOpen({ page })}>
                {t('help.finder.readHelp')}
              </Button>
              <Button
                size="xs"
                variant="light"
                component={Link}
                to={goal === 'explore' ? '/connections' : '/projects'}
              >
                {t(goal === 'explore' ? 'help.finder.toConnections' : 'help.finder.toProjects')}
              </Button>
            </Group>
          </Stack>
        </Card>
      )}
    </Stack>
  );
}

/**
 * Centro de ayuda (H2, `/help`): índice por grupos, buscador en el texto de todas las páginas, el asistente «¿Qué
 * operación necesito?» y la página elegida. La página va en `?page=` y la sección en el `#`, para enlazarlas.
 */
export function HelpCenterPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const pages = useAllPages();
  const slug = params.get('page') ?? 'inicio';
  const anchor = location.hash ? location.hash.slice(1) : undefined;
  const open = (topic: HelpTopic) =>
    void navigate(`/help?page=${topic.page}${topic.anchor ? `#${topic.anchor}` : ''}`);
  const results = useMemo(() => (pages.data ? searchHelp(pages.data, query) : []), [pages.data, query]);

  return (
    <Stack maw={1200}>
      <PageTitle>{t('help.centerTitle')}</PageTitle>
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Stack gap="xs" component="nav" aria-label={t('help.index')}>
            <TextInput
              label={t('help.search')}
              value={query}
              onChange={(event) => setQuery(event.currentTarget.value)}
            />
            {query.trim().length >= 2 ? (
              <>
                <Text size="xs" c="dimmed" aria-live="polite">
                  {t('help.resultsCount', { count: results.length })}
                </Text>
                <Stack gap={2} role="list" aria-label={t('help.results')}>
                  {results.map((r) => (
                    <div role="listitem" key={`${r.slug}#${r.anchor ?? ''}#${r.section}`}>
                      <NavLink
                        component="button"
                        type="button"
                        label={r.section ? `${r.pageTitle} › ${r.section}` : r.pageTitle}
                        description={r.snippet}
                        onClick={() => open({ page: r.slug, anchor: r.anchor })}
                      />
                    </div>
                  ))}
                </Stack>
              </>
            ) : (
              <>
                <NavLink
                  component="button"
                  type="button"
                  label={t('help.finder.title')}
                  leftSection={<IconCompass size={16} aria-hidden />}
                  active={slug === FINDER}
                  aria-current={slug === FINDER ? 'page' : undefined}
                  onClick={() => open({ page: FINDER })}
                />
                {HELP_GROUPS.map((group) => (
                  <Stack key={group} gap={0} role="group" aria-label={t(`help.groups.${group}`)}>
                    <Text size="xs" fw={700} c="dimmed" tt="uppercase" mt="sm" px="sm">
                      {t(`help.groups.${group}`)}
                    </Text>
                    {(pages.data ?? HELP_PAGES.map((p) => ({ ...p, title: p.slug })))
                      .filter((p) => p.group === group)
                      .map((p) => (
                        <NavLink
                          key={p.slug}
                          component="button"
                          type="button"
                          label={p.title}
                          active={slug === p.slug}
                          aria-current={slug === p.slug ? 'page' : undefined}
                          onClick={() => open({ page: p.slug })}
                        />
                      ))}
                  </Stack>
                ))}
              </>
            )}
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder>
            {slug === FINDER ? (
              <OperationFinder onOpen={open} />
            ) : (
              <HelpContent topic={{ page: slug, anchor }} onNavigate={open} />
            )}
          </Card>
          <Text size="xs" c="dimmed" mt="xs">
            {t('help.shortcut')}{' '}
            <Anchor component={Link} to="/help?page=inicio#ayuda" size="xs" underline="always">
              {t('help.howTo')}
            </Anchor>
          </Text>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
