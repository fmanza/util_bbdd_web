import { Button, Stack, Text, Title } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { DataTable } from '../../components/DataTable';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import type { Column } from '../../components/tableState';
import { useListState } from '../../components/useListState';
import { RevokeTokenModal } from './RevokeTokenModal';
import { tokenColumns } from './tokenColumns';
import { type AdminToken, useAllTokens, useRevokeAnyToken } from './useTokens';

/** Tokens de API de todos los usuarios, en *Administración → Sesiones* (permiso `sessions.manage`). */
export function AllTokens() {
  const { t } = useTranslation();
  const list = useListState();
  const tokens = useAllTokens(list.state);
  const revoke = useRevokeAnyToken();
  const [revoking, setRevoking] = useState<AdminToken | null>(null);

  const columns: Column<AdminToken>[] = [
    { key: 'username', header: t('auth.username'), cell: (token) => token.username },
    ...(tokenColumns(t) as Column<AdminToken>[]),
    {
      key: 'actions',
      header: t('common.actions'),
      hiddenHeader: true,
      cell: (token) => (
        <Button
          size="xs"
          color="red"
          variant="light"
          aria-label={t('tokens.revokeLabelOther', { name: token.name, username: token.username })}
          onClick={() => setRevoking(token)}
        >
          {t('tokens.revoke')}
        </Button>
      ),
    },
  ];

  return (
    <Stack>
      <Title order={3}>{t('tokens.title')}</Title>
      <Text c="dimmed">{t('tokens.adminIntro')}</Text>
      {tokens.isPending && <Loading />}
      {tokens.isError && <ErrorAlert error={tokens.error} />}
      {tokens.data && (
        <DataTable
          mode="server"
          label={t('tokens.title')}
          searchLabel={t('tokens.search')}
          empty={t('tokens.adminEmpty')}
          columns={columns}
          rowKey={(token) => token.id}
          rows={tokens.data.items}
          total={tokens.data.total}
          minWidth={820}
          {...list.table}
        />
      )}
      {revoking && (
        <RevokeTokenModal
          token={revoking}
          username={revoking.username}
          revoke={revoke}
          onClose={() => {
            setRevoking(null);
            revoke.reset();
          }}
        />
      )}
    </Stack>
  );
}
