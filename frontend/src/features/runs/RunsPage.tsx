import { Center, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { PageTitle } from '../../components/PageTitle';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { useListState } from '../../components/useListState';
import { RunsTable } from './RunsTable';
import { useMyRuns } from './useRuns';

/** Ejecuciones recientes de todos mis proyectos. */
export function RunsPage() {
  const { t } = useTranslation();
  const list = useListState();
  const { data, isPending, isError, error } = useMyRuns(list.state);

  return (
    <Stack>
      <PageTitle>{t('runs.title')}</PageTitle>
      <Text c="dimmed">{t('runs.intro')}</Text>
      {isPending && (
        <Center>
          <Loading />
        </Center>
      )}
      {isError && <ErrorAlert error={error} />}
      {data && (
        <RunsTable
          runs={data.items}
          total={data.total}
          showProject
          label={t('runs.title')}
          empty={t('runs.empty')}
          {...list.table}
        />
      )}
    </Stack>
  );
}
