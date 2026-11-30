import { ActionIcon, Box, Button, Group, Text, Tooltip } from '@mantine/core';
import { IconExternalLink, IconMinus, IconPlus } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

/** Zoom de 25 % a 400 %, en pasos de 25 %. */
const MIN_ZOOM = 0.25;
const MAX_ZOOM = 4;
const STEP = 0.25;

/**
 * Visor de una imagen grande (ADR-016, regla 8): ajustada al ancho al entrar, con zoom y tamaño real, desplazamiento
 * dentro de su marco y «Abrir en pestaña nueva». Un SVG se carga como `<img>`: el navegador no ejecuta sus scripts ni
 * carga recursos externos, y la URL de vista previa lleva además la CSP `sandbox` del backend.
 */
export function ImageViewer({ src, alt, title }: { src: string; alt: string; title: string }) {
  const { t } = useTranslation();
  // `null` = ajustar al ancho; un número = escala sobre el tamaño real.
  const [zoom, setZoom] = useState<number | null>(null);
  const [natural, setNatural] = useState<number | null>(null);
  const scale = (delta: number) =>
    setZoom((current) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, (current ?? 1) + delta)));
  const width = zoom === null || natural === null ? '100%' : `${Math.round(natural * zoom)}px`;

  return (
    <Box>
      <Group justify="space-between" gap="xs" mb={4} wrap="wrap">
        <Text size="sm" fw={500}>
          {title}
        </Text>
        <Group gap={4} wrap="nowrap">
          <Button
            size="compact-xs"
            variant={zoom === null ? 'light' : 'subtle'}
            onClick={() => setZoom(null)}
          >
            {t('results.image.fit')}
          </Button>
          <Button size="compact-xs" variant={zoom === 1 ? 'light' : 'subtle'} onClick={() => setZoom(1)}>
            100 %
          </Button>
          <Tooltip label={t('results.image.zoomOut')} withArrow>
            <ActionIcon variant="subtle" onClick={() => scale(-STEP)} aria-label={t('results.image.zoomOut')}>
              <IconMinus size={14} aria-hidden />
            </ActionIcon>
          </Tooltip>
          <Text size="xs" c="dimmed" w={40} ta="center" aria-live="polite">
            {zoom === null ? t('results.image.fitShort') : `${Math.round(zoom * 100)} %`}
          </Text>
          <Tooltip label={t('results.image.zoomIn')} withArrow>
            <ActionIcon variant="subtle" onClick={() => scale(STEP)} aria-label={t('results.image.zoomIn')}>
              <IconPlus size={14} aria-hidden />
            </ActionIcon>
          </Tooltip>
          <Tooltip label={t('results.image.open')} withArrow>
            <ActionIcon
              component="a"
              href={src}
              target="_blank"
              rel="noopener noreferrer"
              variant="subtle"
              aria-label={t('results.image.openLabel', { name: title })}
            >
              <IconExternalLink size={14} aria-hidden />
            </ActionIcon>
          </Tooltip>
        </Group>
      </Group>
      <Box
        tabIndex={0}
        role="region"
        aria-label={t('results.image.frame', { name: title })}
        style={{
          overflow: 'auto',
          maxHeight: '70vh',
          border: '1px solid var(--mantine-color-default-border)',
          borderRadius: 'var(--mantine-radius-sm)',
          background: 'var(--mantine-color-body)',
        }}
      >
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onLoad={(event) => setNatural(event.currentTarget.naturalWidth || null)}
          style={{ display: 'block', width, maxWidth: zoom === null ? '100%' : 'none', height: 'auto' }}
        />
      </Box>
    </Box>
  );
}
