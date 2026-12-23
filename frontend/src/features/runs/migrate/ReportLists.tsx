import { Badge, List, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { NO_CLIP_BADGE } from '../results/badges';
import { ReportTable } from '../results/ReportTable';
import type { MigrationReport } from './useMigrate';

/** Listas del modo seco: lo que ya existe, lo que el destino rechaza y las vistas. */

type RejectedObject = NonNullable<MigrationReport['objects']>[number];
type ViewCheck = NonNullable<MigrationReport['views']>[number];

/** Tablas y vistas del plan que ya están en el destino. */
export function Conflicts({ names, runId }: { names: readonly string[]; runId: string }) {
  const { t } = useTranslation();
  const itself = (name: string) => name;
  return (
    <ReportTable
      rows={names}
      rowKey={itself}
      columns={[
        {
          key: 'name',
          header: t('migrate.report.object'),
          rowHeader: true,
          sortable: true,
          searchable: true,
          value: itself,
          cell: itself,
        },
      ]}
      label={t('migrate.report.conflictsTitle')}
      searchLabel={t('migrate.report.searchObject')}
      filename={`migracion_ya_existen_${runId}`}
      short={
        <List size="sm" style={{ overflowWrap: 'anywhere' }}>
          {names.map((name) => (
            <List.Item key={name}>{name}</List.Item>
          ))}
        </List>
      }
    />
  );
}

/** Tablas, índices y claves que el destino no admite, con su error. */
export function RejectedObjects({ items, runId }: { items: readonly RejectedObject[]; runId: string }) {
  const { t } = useTranslation();
  return (
    <ReportTable
      rows={items}
      rowKey={(_, index) => index}
      columns={[
        {
          key: 'statement',
          header: t('migrate.report.objects'),
          searchable: true,
          value: (o) => o.statement,
          cell: (o) => (
            <Text size="sm" ff="monospace" style={{ overflowWrap: 'anywhere' }}>
              {o.statement}
            </Text>
          ),
        },
        {
          key: 'error',
          header: t('migrate.report.detail'),
          sortable: true,
          searchable: true,
          value: (o) => o.error,
          cell: (o) => o.error,
        },
      ]}
      label={t('migrate.report.objects')}
      searchLabel={t('migrate.report.searchStatement')}
      filename={`migracion_rechazados_${runId}`}
    />
  );
}

/** Si el destino admite cada vista. */
export function ViewChecks({ items, runId }: { items: readonly ViewCheck[]; runId: string }) {
  const { t } = useTranslation();
  const valid = (v: ViewCheck) => t(`migrate.report.valid.${String(v.valid)}`);
  const detail = (v: ViewCheck) => v.error ?? v.method;
  return (
    <ReportTable
      rows={items}
      rowKey={(v) => v.view}
      columns={[
        {
          key: 'view',
          header: t('migrate.report.view'),
          rowHeader: true,
          sortable: true,
          searchable: true,
          value: (v) => v.view,
          cell: (v) => v.view,
        },
        {
          key: 'valid',
          header: t('migrate.report.validation'),
          nowrap: true,
          sortable: true,
          searchable: true,
          value: valid,
          cell: (v) => (
            <Badge
              color={v.valid === false ? 'red' : v.valid ? 'green' : 'gray'}
              variant="light"
              {...NO_CLIP_BADGE}
            >
              {valid(v)}
            </Badge>
          ),
        },
        {
          key: 'detail',
          header: t('migrate.report.detail'),
          searchable: true,
          value: detail,
          cell: detail,
        },
      ]}
      label={t('migrate.report.views')}
      searchLabel={t('migrate.report.searchView')}
      filename={`migracion_vistas_${runId}`}
    />
  );
}
