import { Alert, Button, Group, Stack, Text } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { PageTitle } from '../../components/PageTitle';
import { DataTable } from '../../components/DataTable';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import type { Column } from '../../components/tableState';
import { can, useMe } from '../auth/useAuth';
import { CreateTokenModal } from './CreateTokenModal';
import { RevokeTokenModal } from './RevokeTokenModal';
import { tokenColumns } from './tokenColumns';
import { type ApiToken, useMyTokens, useRevokeMyToken } from './useTokens';

/** «Tokens de API» de la cuenta (M4): crear, ver y revocar los propios. */
export function MyTokensPage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const tokens = useMyTokens();
  const revoke = useRevokeMyToken();
  const [creating, setCreating] = useState(false);
  const [revoking, setRevoking] = useState<ApiToken | null>(null);
  const allowed = me ? can(me, 'tokens.use') : false;

  const columns: Column<ApiToken>[] = [
    ...tokenColumns(t),
    {
      key: 'actions',
      header: t('common.actions'),
      hiddenHeader: true,
      cell: (token) => (
        <Button
          size="xs"
          color="red"
          variant="light"
          aria-label={t('tokens.revokeLabel', { name: token.name })}
          onClick={() => setRevoking(token)}
        >
          {t('tokens.revoke')}
        </Button>
      ),
    },
  ];

  return (
    <Stack>
      <Group justify="space-between">
        <PageTitle>{t('tokens.title')}</PageTitle>
        {allowed && tokens.data && <Button onClick={() => setCreating(true)}>{t('tokens.new')}</Button>}
      </Group>
      <Text c="dimmed">{t('tokens.intro')}</Text>
      {me && !allowed && <Alert color="blue">{t('tokens.noPermission')}</Alert>}
      {tokens.isPending && <Loading />}
      {tokens.isError && <ErrorAlert error={tokens.error} />}
      {tokens.data && (allowed || tokens.data.items.length > 0) && (
        <DataTable
          mode="client"
          label={t('tokens.title')}
          searchLabel={t('tokens.searchMine')}
          empty={t('tokens.empty')}
          columns={columns}
          rowKey={(token) => token.id}
          rows={tokens.data.items}
          minWidth={720}
        />
      )}
      {creating && tokens.data && (
        <CreateTokenModal maxDays={tokens.data.max_days} onClose={() => setCreating(false)} />
      )}
      {revoking && (
        <RevokeTokenModal
          token={revoking}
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
