import { ActionIcon, Button, Tooltip } from '@mantine/core';
import { IconHelp } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

import { useHelp } from './helpContext';
import type { HelpTopic } from './helpMap';

/** Botón «?» de la cabecera (H1): abre la ayuda de la pantalla actual (también F1). */
export function HelpButton() {
  const { t } = useTranslation();
  const { openHelp } = useHelp();
  return (
    <Tooltip label={t('help.openShortcut')} withArrow>
      <ActionIcon
        variant="subtle"
        color="gray"
        size="lg"
        onClick={() => openHelp()}
        aria-label={t('help.open')}
      >
        <IconHelp size={20} stroke={1.6} aria-hidden />
      </ActionIcon>
    </Tooltip>
  );
}

/** «Cómo leer esta sección» (H3) o «Más información» (H4): abre la ayuda en `topic`. */
export function HelpLink({
  topic,
  label,
  compact = false,
}: {
  topic: HelpTopic;
  label: string;
  compact?: boolean;
}) {
  const { t } = useTranslation();
  const { openHelp } = useHelp();
  if (compact) {
    return (
      <Tooltip label={label} withArrow>
        <ActionIcon
          variant="subtle"
          color="gray"
          size="sm"
          onClick={() => openHelp(topic)}
          aria-label={label}
        >
          <IconHelp size={16} aria-hidden />
        </ActionIcon>
      </Tooltip>
    );
  }
  return (
    <Button
      size="compact-xs"
      variant="subtle"
      leftSection={<IconHelp size={14} aria-hidden />}
      onClick={() => openHelp(topic)}
    >
      {label || t('help.howToRead')}
    </Button>
  );
}
