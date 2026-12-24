import { Pagination } from '@mantine/core';
import { useTranslation } from 'react-i18next';

/** Páginas de una lista, con nombre accesible en «anterior» y «siguiente»; con una sola página, nada. */
export function ListPagination({
  pages,
  page,
  onPage,
}: {
  pages: number;
  page: number;
  onPage: (page: number) => void;
}) {
  const { t } = useTranslation();
  if (pages <= 1) return null;
  return (
    <Pagination
      total={pages}
      value={page}
      onChange={onPage}
      size="sm"
      getControlProps={(control) =>
        control === 'previous'
          ? { 'aria-label': t('lists.previous') }
          : control === 'next'
            ? { 'aria-label': t('lists.next') }
            : {}
      }
    />
  );
}
