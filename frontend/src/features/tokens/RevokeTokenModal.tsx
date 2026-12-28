import { Button, Group, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Modal } from '../../components/Modal';
import type { ApiToken } from './useTokens';

/** Confirmación de revocar un token, propio o de otro usuario (`username`). */
export function RevokeTokenModal({
  token,
  username,
  revoke,
  onClose,
}: {
  token: ApiToken;
  username?: string | undefined;
  revoke: {
    isPending: boolean;
    isError: boolean;
    error: Error | null;
    mutate: (id: number, options: { onSuccess: () => void }) => void;
  };
  onClose: () => void;
}) {
  const { t } = useTranslation();
  return (
    <Modal opened onClose={onClose} title={t('tokens.revokeTitle')}>
      <Stack>
        <Text>
          {username
            ? t('tokens.revokeBodyOther', { name: token.name, username })
            : t('tokens.revokeBody', { name: token.name })}
        </Text>
        {revoke.isError && <ErrorAlert error={revoke.error} />}
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button
            color="red"
            loading={revoke.isPending}
            onClick={() => revoke.mutate(token.id, { onSuccess: onClose })}
          >
            {t('tokens.revoke')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}
