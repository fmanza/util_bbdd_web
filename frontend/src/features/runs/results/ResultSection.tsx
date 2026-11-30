import { Card, Group, Stack, Text, Title, UnstyledButton } from '@mantine/core';
import { IconChevronDown } from '@tabler/icons-react';
import { type ReactNode, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { HelpLink } from '../../../help/HelpButton';
import type { HelpTopic } from '../../../help/helpMap';

interface ResultSectionProps {
  /** Identificador estable: `id` del título y del cuerpo (`<id>-title`, `<id>-body`). */
  id: string;
  title: ReactNode;
  /** Texto breve junto al título que se ve también plegada (recuento, tamaño…). */
  summary?: ReactNode;
  /** Distintivos junto al título (p. ej. «Con plantilla»). */
  badges?: ReactNode;
  /** Acciones a la derecha (descarga principal, ZIP, abrir…): visibles también con la sección plegada. */
  actions?: ReactNode;
  /** Abierta al entrar (regla del proyecto: con más de una sección, las secundarias empiezan plegadas). */
  defaultOpen?: boolean;
  /** Ayuda de la sección (H3): «Cómo leer esta sección» abre la página en su ancla. */
  help?: HelpTopic | undefined;
  children?: ReactNode;
}

/**
 * Sección de resultados de una ejecución (ADR-016): tarjeta con un título que la pliega y despliega, resumen y acciones
 * siempre visibles y el contenido debajo. Plegada no monta el contenido: un iframe o una lista larga no se cargan
 * hasta abrirla.
 */
export function ResultSection({
  id,
  title,
  summary,
  badges,
  actions,
  defaultOpen = true,
  help,
  children,
}: ResultSectionProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(defaultOpen);
  const titleId = `${id}-title`;
  const bodyId = `${id}-body`;
  return (
    <Card withBorder component="section" aria-labelledby={titleId}>
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap" gap="xs">
          <Group gap="xs" wrap="wrap">
            <Title order={3} id={titleId}>
              <UnstyledButton
                onClick={() => setOpen((o) => !o)}
                aria-expanded={open}
                aria-controls={bodyId}
                style={{ font: 'inherit', color: 'inherit' }}
              >
                <Group gap={6} wrap="nowrap">
                  <IconChevronDown
                    size={20}
                    aria-hidden
                    style={{
                      transform: open ? undefined : 'rotate(-90deg)',
                      transition: 'transform 150ms',
                      flexShrink: 0,
                    }}
                  />
                  <span>{title}</span>
                </Group>
              </UnstyledButton>
            </Title>
            {badges}
            {summary !== undefined && (
              <Text size="sm" c="dimmed">
                {summary}
              </Text>
            )}
          </Group>
          {(actions || help) && (
            <Group gap="xs" wrap="wrap">
              {help && <HelpLink topic={help} label={t('help.howToRead')} />}
              {actions}
            </Group>
          )}
        </Group>
        {open && (
          <Stack id={bodyId} gap="sm">
            {children}
          </Stack>
        )}
      </Stack>
    </Card>
  );
}
