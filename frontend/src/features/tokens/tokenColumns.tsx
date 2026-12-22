import { Badge, Code, Group, Text } from '@mantine/core';
import type { TFunction } from 'i18next';

import { formatDateTime } from '../../components/format';
import type { Column } from '../../components/tableState';
import { NO_CLIP_BADGE } from '../runs/results/badges';
import type { ApiToken } from './useTokens';

/** Columnas comunes de «Mis tokens» y de la lista de administración. */
export function tokenColumns(t: TFunction): Column<ApiToken>[] {
  return [
    {
      key: 'name',
      header: t('tokens.name'),
      cell: (token) => (
        <>
          <Text size="sm">{token.name}</Text>
          <Code>{`ubw_pat_${token.prefix}…`}</Code>
        </>
      ),
    },
    {
      key: 'scopes',
      header: t('tokens.scopes'),
      cell: (token) => (
        <Group gap={4}>
          {token.scopes.map((scope) => (
            <Badge key={scope} variant="light" tt="none" {...NO_CLIP_BADGE}>
              {t(`tokens.scope.${scope.replace(':', '_')}.label`)}
            </Badge>
          ))}
        </Group>
      ),
    },
    {
      key: 'last_used_at',
      header: t('tokens.lastUsed'),
      cell: (token) => (token.last_used_at ? formatDateTime(token.last_used_at) : t('tokens.neverUsed')),
    },
    {
      key: 'expires_at',
      header: t('tokens.expires'),
      cell: (token) =>
        new Date(token.expires_at) <= new Date() ? (
          <Badge color="gray" variant="light" {...NO_CLIP_BADGE}>
            {t('tokens.expired')}
          </Badge>
        ) : (
          formatDateTime(token.expires_at)
        ),
    },
  ];
}
