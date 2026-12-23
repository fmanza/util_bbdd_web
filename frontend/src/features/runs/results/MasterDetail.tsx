import { Card, Grid, NavLink, Stack, Text, TextInput } from '@mantine/core';
import { type ReactNode, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { LetterBar } from '../../../components/LetterBar';
import { groupByLetter, LETTER_THRESHOLD } from '../../../components/letters';
import { ListPagination } from '../../../components/ListPagination';

interface MasterDetailProps<T> {
  items: readonly T[];
  itemKey: (item: T) => string;
  /** Nombre del elemento: se lista y se busca por él. */
  itemLabel: (item: T) => string;
  itemDescription?: (item: T) => ReactNode;
  /** Distintivos a la derecha (estado, avisos…). */
  itemBadges?: (item: T) => ReactNode;
  renderDetail: (item: T) => ReactNode;
  /** Nombre accesible de la lista. */
  listLabel: string;
  searchLabel: string;
  /** Filtros propios encima de la lista (estado, severidad…); filtran `items` desde fuera. */
  filters?: ReactNode;
  /** Botones por letra con más de {@link LETTER_THRESHOLD} elementos: solo si `itemLabel` es un nombre. */
  letters?: boolean;
  /** Elemento abierto mientras no se elige otro (por defecto, el primero de la página). */
  initialKey?: string | undefined;
  /** Texto debajo de la lista. */
  footer?: ReactNode;
  pageSize?: number;
}

/**
 * Lista con búsqueda y paginación a la izquierda y detalle del elemento elegido a la derecha (ADR-016, regla 2), al
 * estilo del visor Markdown. Para cientos o miles de elementos: nunca se pinta más de una página de la lista. En
 * pantallas estrechas, la lista va encima del detalle.
 */
export function MasterDetail<T>({
  items,
  itemKey,
  itemLabel,
  itemDescription,
  itemBadges,
  renderDetail,
  listLabel,
  searchLabel,
  filters,
  letters: withLetters = false,
  initialKey,
  footer,
  pageSize = 20,
}: MasterDetailProps<T>) {
  const { t } = useTranslation();
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [wantedLetter, setWantedLetter] = useState<string | null>(null);
  const [chosenKey, setChosenKey] = useState<string | null>(null);
  const selectedKey = chosenKey ?? initialKey;

  const needle = query.trim().toLowerCase();
  // Como en `NameList`: al buscar no hay letras.
  const groups = useMemo(
    () =>
      withLetters && !needle && items.length > LETTER_THRESHOLD
        ? groupByLetter(items, itemLabel)
        : new Map<string, T[]>(),
    [withLetters, needle, items, itemLabel],
  );
  const letters = [...groups.keys()];
  const letter = wantedLetter !== null && groups.has(wantedLetter) ? wantedLetter : null;
  const found = useMemo(
    () => (needle ? items.filter((item) => itemLabel(item).toLowerCase().includes(needle)) : items),
    [items, itemLabel, needle],
  );
  const matches = (letter === null ? undefined : groups.get(letter)) ?? found;
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  const current = Math.min(page, pages);
  const shown = matches.slice((current - 1) * pageSize, current * pageSize);
  const selected = matches.find((item) => itemKey(item) === selectedKey) ?? shown[0];

  return (
    <Grid gap="md">
      <Grid.Col span={{ base: 12, md: 4 }}>
        <Stack gap="xs">
          <TextInput
            label={searchLabel}
            value={query}
            onChange={(event) => {
              setQuery(event.currentTarget.value);
              setPage(1);
            }}
          />
          {filters}
          {letters.length > 0 && (
            <LetterBar
              all
              letters={letters}
              active={letter}
              onSelect={(next) => {
                setWantedLetter(next);
                setPage(1);
              }}
            />
          )}
          <Text size="xs" c="dimmed" aria-live="polite">
            {t('results.masterDetail.count', { shown: matches.length, total: items.length })}
          </Text>
          <Stack gap={0} role="list" aria-label={listLabel}>
            {shown.map((item) => {
              const key = itemKey(item);
              const active = selected !== undefined && itemKey(selected) === key;
              return (
                <div role="listitem" key={key}>
                  <NavLink
                    component="button"
                    type="button"
                    active={active}
                    aria-current={active ? 'true' : undefined}
                    label={itemLabel(item)}
                    description={itemDescription?.(item)}
                    rightSection={itemBadges?.(item)}
                    onClick={() => setChosenKey(key)}
                  />
                </div>
              );
            })}
          </Stack>
          {matches.length === 0 && (
            <Text size="sm" c="dimmed">
              {t('results.masterDetail.noMatches')}
            </Text>
          )}
          <ListPagination pages={pages} page={current} onPage={setPage} />
          {footer}
        </Stack>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 8 }}>
        {selected !== undefined ? <Card withBorder>{renderDetail(selected)}</Card> : null}
      </Grid.Col>
    </Grid>
  );
}
