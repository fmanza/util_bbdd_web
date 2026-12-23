import { Anchor, Stack, Text, TextInput } from '@mantine/core';
import { type ReactNode, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { NameList } from '../../../components/NameList';

const PAGE_SIZE = 30;
const itself = (name: string) => name;

/**
 * Nombres en una línea y, con más de `shown`, un botón que abre la lista entera con búsqueda, letras y páginas
 * (ADR-016, regla 2): nunca «y N más» sin forma de verlos.
 */
export function ExpandableNames({
  names,
  label,
  intro,
  size = 'sm',
  shown = 30,
}: {
  names: readonly string[];
  /** Nombre accesible de la lista abierta. */
  label: string;
  /** Texto delante de los nombres, en la misma línea. */
  intro?: ReactNode;
  size?: 'xs' | 'sm';
  /** Nombres que se ven sin abrir la lista. */
  shown?: number;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const matches = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return needle ? names.filter((name) => name.toLowerCase().includes(needle)) : names;
  }, [names, query]);
  if (names.length === 0) return null;
  const long = names.length > shown;
  return (
    <Stack gap={4}>
      <Text size={size} style={{ wordBreak: 'break-word' }}>
        {intro}
        {intro && ' '}
        {!open && names.slice(0, shown).join(', ')}
        {!open && long && '…'}{' '}
        {long && (
          <Anchor
            component="button"
            type="button"
            size={size}
            aria-expanded={open}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? t('results.names.hide') : t('results.names.show', { count: names.length })}
          </Anchor>
        )}
      </Text>
      {open && long && (
        <>
          <TextInput
            label={t('results.names.search')}
            size="xs"
            maw={320}
            value={query}
            onChange={(event) => setQuery(event.currentTarget.value)}
            onKeyDown={(event) => {
              // Dentro del formulario de lanzar: Intro en la búsqueda no lo envía.
              if (event.key === 'Enter') event.preventDefault();
            }}
          />
          <NameList
            items={matches}
            itemKey={itself}
            itemLabel={itself}
            label={label}
            query={query}
            pageSize={PAGE_SIZE}
          />
        </>
      )}
    </Stack>
  );
}
