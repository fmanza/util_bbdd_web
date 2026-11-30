import { Button, Drawer, Group, Stack } from '@mantine/core';
import { IconBook } from '@tabler/icons-react';
import { type ReactNode, useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';

import { HelpContent } from './HelpContent';
import { HelpContext } from './helpContext';
import { type HelpTopic, topicForPath } from './helpMap';

/** Teclas que abren la ayuda: F1 siempre; «?» fuera de un campo de texto. */
function isHelpKey(event: KeyboardEvent): boolean {
  if (event.key === 'F1') return true;
  if (event.key !== '?' || event.ctrlKey || event.metaKey || event.altKey) return false;
  const target = event.target as HTMLElement | null;
  return !(target?.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target?.tagName ?? ''));
}

/**
 * Ayuda contextual (H1, ADR-016 regla 10): panel lateral con la página de la pantalla actual. Lo abren el botón «?» de
 * la cabecera, F1, «?», los enlaces «Cómo leer esta sección» y los iconos de las tarjetas de «Lanzar ejecución». El
 * `Drawer` de Mantine atrapa el foco, se cierra con Esc y devuelve el foco a quien lo abrió.
 */
export function HelpProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  const [screenTopic, setScreenTopic] = useState<HelpTopic | null>(null);
  const [topic, setTopic] = useState<HelpTopic | null>(null);

  const openHelp = useCallback(
    (next?: HelpTopic) => setTopic(next ?? screenTopic ?? topicForPath(location.pathname)),
    [screenTopic, location.pathname],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!isHelpKey(event)) return;
      event.preventDefault();
      openHelp();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [openHelp]);

  const value = useMemo(() => ({ openHelp, setScreenTopic }), [openHelp]);
  const center = topic && `/help?page=${topic.page}${topic.anchor ? `#${topic.anchor}` : ''}`;

  return (
    <HelpContext.Provider value={value}>
      {children}
      <Drawer
        opened={topic !== null}
        onClose={() => setTopic(null)}
        position="right"
        size="lg"
        // Por encima de los modales (200 en Mantine): la ayuda se abre también desde «Lanzar ejecución».
        zIndex={400}
        title={t('help.title')}
        aria-label={t('help.title')}
      >
        {topic && (
          <Stack>
            <HelpContent topic={topic} onNavigate={setTopic} />
            <Group justify="flex-end">
              <Button
                variant="light"
                leftSection={<IconBook size={16} aria-hidden />}
                onClick={() => {
                  setTopic(null);
                  if (center) void navigate(center);
                }}
              >
                {t('help.openCenter')}
              </Button>
            </Group>
          </Stack>
        )}
      </Drawer>
    </HelpContext.Provider>
  );
}
