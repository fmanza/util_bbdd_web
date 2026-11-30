import { Loader, Typography } from '@mantine/core';
import { type MouseEvent, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../components/ErrorAlert';
import { type HelpTopic, topicFromHref } from './helpMap';
import { HELP_ID_PREFIX, useHelpPage } from './useHelpPage';

/**
 * Página de ayuda con formato, **en línea** (no en un iframe: la leen los lectores de pantalla y la búsqueda del
 * navegador). Los enlaces `pagina.md#ancla` navegan dentro de la ayuda; los de fuera se abren en otra pestaña; al
 * cambiar de tema se desplaza a su ancla.
 */
export function HelpContent({
  topic,
  onNavigate,
}: {
  topic: HelpTopic;
  onNavigate: (topic: HelpTopic) => void;
}) {
  const { t } = useTranslation();
  const page = useHelpPage(topic.page);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = container.current;
    if (!root || !page.data) return;
    const target = topic.anchor
      ? root.querySelector(`[id="${CSS.escape(HELP_ID_PREFIX + topic.anchor)}"]`)
      : null;
    (target ?? root).scrollIntoView({ block: 'start' });
  }, [page.data, topic.anchor]);

  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    const link = (event.target as HTMLElement).closest('a');
    const href = link?.getAttribute('href');
    if (!link || !href) return;
    if (href.startsWith('#')) {
      event.preventDefault();
      onNavigate({ page: topic.page, anchor: href.slice(1) });
      return;
    }
    const internal = topicFromHref(href);
    if (internal) {
      event.preventDefault();
      onNavigate(internal);
      return;
    }
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  };

  if (page.isPending) return <Loader size="sm" aria-label={t('common.loading')} />;
  if (page.isError) return <ErrorAlert error={page.error} />;
  return (
    <Typography>
      {/* Al saltar a una sección, que no quede bajo la cabecera fija del panel o de la aplicación. */}
      <style>{'.ubw-help, .ubw-help [id] { scroll-margin-top: 72px; }'}</style>
      {/* Salida de `marked` saneada con DOMPurify (`sanitizeMarkdownHtml`). */}
      <div
        ref={container}
        className="ubw-help"
        onClick={onClick}
        dangerouslySetInnerHTML={{ __html: page.data.html }}
      />
    </Typography>
  );
}
