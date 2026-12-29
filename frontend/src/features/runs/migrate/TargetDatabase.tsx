import { Alert, Button, Group, NativeSelect, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { InlineAction } from '../../../components/InlineAction';
import { Loading } from '../../../components/Loading';
import { CreateDatabaseModal } from './CreateDatabaseModal';
import type { PlanText } from './databaseText';
import { type CreatedDatabase, useTargetDatabases } from './useMigrate';

interface TargetDatabaseProps {
  projectId: number;
  alias: string;
  engine: string;
  /** Base elegida; '' = la de la conexión. */
  value: string;
  onChange: (database: string) => void;
  /** Charset y collation que el plan fija para las tablas. */
  planText: PlanText;
}

/**
 * Base de datos de destino (3.15.0): la lista sale del servidor con la de la conexión elegida; si no se puede leer, se
 * escribe a mano. «Crear base de datos…» la crea vacía y la deja elegida.
 */
export function TargetDatabase({ projectId, alias, engine, value, onChange, planText }: TargetDatabaseProps) {
  const { t } = useTranslation();
  const databases = useTargetDatabases(projectId, alias);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<CreatedDatabase | null>(null);
  const label = t('migrate.database.label');
  const rows = databases.data ?? [];
  const current = rows.find((row) => row.current);
  const chosen = rows.find((row) => (value ? row.name === value : row.current));
  const others = rows.filter((row) => !row.current);
  // La recién creada se puede elegir aunque la lista todavía no se haya vuelto a leer.
  const names = new Set(others.map((row) => row.name));
  const options = [
    {
      value: '',
      label: current
        ? t('migrate.database.connection', { name: current.name })
        : t('migrate.database.connectionUnknown'),
    },
    ...others.map((row) => ({
      value: row.name,
      label: row.can_create === false ? t('migrate.database.noCreate', { name: row.name }) : row.name,
    })),
    ...(value && !names.has(value) ? [{ value, label: value }] : []),
  ];

  return (
    <Stack gap="xs">
      <Group align="flex-start" wrap="wrap">
        {databases.isError ? (
          <TextInput
            label={label}
            description={t('migrate.database.unreadable')}
            value={value}
            onChange={(event) => onChange(event.currentTarget.value.trim())}
            autoComplete="off"
            maw={420}
          />
        ) : (
          <NativeSelect
            label={label}
            value={value}
            onChange={(event) => onChange(event.currentTarget.value)}
            data={options}
            disabled={databases.isPending}
            rightSection={databases.isFetching ? <Loading size="xs" /> : undefined}
          />
        )}
        <InlineAction>
          <Button variant="default" onClick={() => setCreating(true)}>
            {t('migrate.database.create')}
          </Button>
        </InlineAction>
      </Group>
      {chosen?.can_create === false && (
        <Text size="sm" c="orange">
          {t('migrate.database.noCreateHint')}
        </Text>
      )}
      {created && created.name === value && (
        <Alert color="green" title={t('migrate.database.createdTitle', { name: created.name })}>
          {t('migrate.database.created', {
            text: [created.charset, created.collation].filter(Boolean).join(' / ') || '—',
          })}
        </Alert>
      )}
      <CreateDatabaseModal
        key={alias}
        projectId={projectId}
        alias={alias}
        engine={engine}
        planText={planText}
        opened={creating}
        onClose={() => setCreating(false)}
        onCreated={(database) => {
          setCreated(database);
          setCreating(false);
          onChange(database.name);
        }}
      />
    </Stack>
  );
}
