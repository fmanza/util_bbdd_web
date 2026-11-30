import { Button, Group } from '@mantine/core';
import { IconDownload } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';

import { type CsvCell, csvSeparator, downloadText, toCsv } from './csv';

/** Botones de descarga del informe CSV: lo que se ve con el filtro y la tabla entera. */
export function CsvButtons({
  headers,
  filtered,
  all,
  filename,
}: {
  headers: string[];
  filtered: CsvCell[][];
  all: CsvCell[][];
  filename: string;
}) {
  const { t, i18n } = useTranslation();
  const separator = csvSeparator(i18n.language);
  const save = (rows: CsvCell[][], suffix: string) =>
    downloadText(`${filename}${suffix}.csv`, toCsv(headers, rows, separator));
  return (
    <Group gap="xs">
      {filtered.length !== all.length && (
        <Button
          size="xs"
          variant="light"
          leftSection={<IconDownload size={14} aria-hidden />}
          onClick={() => save(filtered, '_filtrado')}
        >
          {t('results.csv.filtered', { count: filtered.length })}
        </Button>
      )}
      <Button
        size="xs"
        variant="light"
        leftSection={<IconDownload size={14} aria-hidden />}
        onClick={() => save(all, '')}
      >
        {t('results.csv.all', { count: all.length })}
      </Button>
    </Group>
  );
}
