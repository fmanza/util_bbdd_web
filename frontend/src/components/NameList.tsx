import { Box, NavLink, ScrollArea, Stack, Text } from '@mantine/core';
import { type ReactNode, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { LetterBar } from './LetterBar';
import { groupByLetter, indexLetter, LETTER_THRESHOLD } from './letters';
import { ListPagination } from './ListPagination';

interface NameListProps<T> {
  /** Elementos ya filtrados por `query`. */
  items: readonly T[];
  itemKey: (item: T) => string;
  itemLabel: (item: T) => string;
  itemDescription?: ((item: T) => ReactNode) | undefined;
  /** Nombre accesible de la lista. */
  label: string;
  /** Texto buscado (lo pinta y lo aplica quien la usa): con búsqueda no hay letras. */
  query: string;
  /** Recuento de la búsqueda; por defecto, el intervalo («1-50 de 600»). */
  matchesText?: ((count: number) => string) | undefined;
  /** Elementos que van siempre primero, fuera de las letras y las páginas (el índice de una sección). */
  pinned?: readonly T[];
  /** Sin `onSelect`, la lista es de solo lectura. */
  onSelect?: ((item: T) => void) | undefined;
  selectedKey?: string | undefined;
  /** Valor de `aria-current` del elegido. */
  current?: 'page' | 'true';
  letters?: boolean;
  pageSize?: number;
  /** Alto fijo de la lista, con su propio desplazamiento. */
  height?: string | undefined;
}

interface Place {
  /** Selección que había al elegir el sitio: con otra, la lista se coloca en el elemento nuevo. */
  selectedKey: string | undefined;
  letter: string | null;
  page: number;
}

/**
 * Lista de nombres para miles de elementos (ADR-016, regla 2): letras (con más de {@link LETTER_THRESHOLD}) y páginas.
 * La letra sola no basta: con prefijos comunes (`MVG_*`), casi todo cae en la misma. Al cambiar el elemento elegido
 * desde fuera (un enlace), la lista se coloca en su letra y su página.
 */
export function NameList<T>({
  items,
  itemKey,
  itemLabel,
  itemDescription,
  label,
  query,
  matchesText,
  pinned = [],
  onSelect,
  selectedKey,
  current = 'true',
  letters: withLetters = true,
  pageSize = 50,
  height,
}: NameListProps<T>) {
  const { t } = useTranslation();
  const [place, setPlace] = useState<Place | null>(null);
  const [found, setFound] = useState({ query, page: 1 });
  const searching = query.trim() !== '';

  const groups = useMemo(() => {
    const paged = withLetters && !searching && items.length > LETTER_THRESHOLD;
    return paged ? groupByLetter(items, itemLabel) : new Map<string, T[]>();
  }, [withLetters, searching, items, itemLabel]);
  const letters = [...groups.keys()];

  const chosen = place && (selectedKey === undefined || place.selectedKey === selectedKey) ? place : null;
  const selected =
    chosen || selectedKey === undefined ? undefined : items.find((x) => itemKey(x) === selectedKey);
  const wanted = chosen ? chosen.letter : selected ? indexLetter(itemLabel(selected)) : null;
  const letter = wanted !== null && groups.has(wanted) ? wanted : (letters[0] ?? null);
  const listed = (letter === null ? undefined : groups.get(letter)) ?? items;

  const pages = Math.max(1, Math.ceil(listed.length / pageSize));
  const browsed = chosen?.page ?? (selected ? Math.floor(listed.indexOf(selected) / pageSize) + 1 : 1);
  const page = Math.min(searching ? (found.query === query ? found.page : 1) : browsed, pages);
  const shown = [...pinned, ...listed.slice((page - 1) * pageSize, page * pageSize)];
  const onPage = (next: number) =>
    searching ? setFound({ query, page: next }) : setPlace({ selectedKey, letter, page: next });

  const range = t('table.range', {
    first: listed.length === 0 ? 0 : (page - 1) * pageSize + 1,
    last: Math.min(page * pageSize, listed.length),
    total: listed.length,
  });
  const matches = searching && matchesText ? matchesText(listed.length) : null;
  const counted = searching || letter !== null || pages > 1;

  const list = (
    <Box role="list" aria-label={label}>
      {shown.map((item) => {
        const key = itemKey(item);
        const active = key === selectedKey;
        return (
          <div role="listitem" key={key}>
            {onSelect ? (
              <NavLink
                component="button"
                type="button"
                label={itemLabel(item)}
                description={itemDescription?.(item)}
                active={active}
                aria-current={active ? current : undefined}
                onClick={() => onSelect(item)}
              />
            ) : (
              <Text size="sm" style={{ wordBreak: 'break-word' }}>
                {itemLabel(item)}
              </Text>
            )}
          </div>
        );
      })}
    </Box>
  );
  return (
    <Stack gap="xs">
      {letter !== null && (
        <LetterBar
          letters={letters}
          active={letter}
          onSelect={(next) => setPlace({ selectedKey, letter: next, page: 1 })}
        />
      )}
      {/* Siempre montado: un `aria-live` que aparece ya con su texto no se anuncia. */}
      <Text size="xs" c="dimmed" aria-live="polite">
        {!counted ? '' : matches === null ? range : pages > 1 ? `${matches} · ${range}` : matches}
      </Text>
      {height ? (
        <ScrollArea h={height} type="auto">
          {list}
        </ScrollArea>
      ) : (
        list
      )}
      <ListPagination pages={pages} page={page} onPage={onPage} />
    </Stack>
  );
}
