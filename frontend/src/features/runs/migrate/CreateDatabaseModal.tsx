import { Alert, Button, Group, NativeSelect, Select, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { Modal } from '../../../components/Modal';
import { collationsOf, defaultCollation, type PlanText, proposedText, sameText } from './databaseText';
import {
  type CreatedDatabase,
  type DatabaseOptions,
  useCreateDatabase,
  useDatabaseOptions,
} from './useMigrate';

/** Collations que se pintan de una vez: SQL Server tiene más de 5000 y se buscan escribiendo. */
const COLLATION_LIMIT = 100;
/** Lo que admite la API (`DatabaseCreateIn`). */
const NAME = /^[A-Za-z_][A-Za-z0-9_$-]*$/;

interface CreateDatabaseModalProps {
  projectId: number;
  alias: string;
  engine: string;
  planText: PlanText;
  opened: boolean;
  onClose: () => void;
  onCreated: (database: CreatedDatabase) => void;
}

export function CreateDatabaseModal(props: CreateDatabaseModalProps) {
  const { t } = useTranslation();
  const { projectId, alias, opened, onClose } = props;
  const options = useDatabaseOptions(projectId, alias, opened);
  return (
    <Modal opened={opened} onClose={onClose} title={t('migrate.database.createTitle', { alias })}>
      {options.isPending ? (
        <Loading size="sm" />
      ) : options.isError ? (
        <ErrorAlert error={options.error} />
      ) : (
        <CreateDatabaseForm {...props} options={options.data} />
      )}
    </Modal>
  );
}

function CreateDatabaseForm({
  projectId,
  alias,
  engine,
  planText,
  options,
  onClose,
  onCreated,
}: CreateDatabaseModalProps & { options: DatabaseOptions }) {
  const { t } = useTranslation();
  const create = useCreateDatabase(projectId, alias);
  const [name, setName] = useState('');
  const [text, setText] = useState(() => proposedText(options, engine, planText));
  const denied = options.can_create === false;
  const valid = NAME.test(name);
  const planCharset = planText.charset;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!valid || denied) return;
        create.mutate(
          { name, charset: text.charset || null, collation: text.collation || null },
          { onSuccess: onCreated },
        );
      }}
    >
      <Stack>
        {create.isError && <ErrorAlert error={create.error} />}
        {denied && (
          <Alert color="orange" title={t('migrate.database.deniedTitle')}>
            {t('migrate.database.denied')}
          </Alert>
        )}
        <TextInput
          label={t('migrate.database.name')}
          description={t('migrate.database.nameHint')}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
          error={name && !valid ? t('migrate.database.nameInvalid') : undefined}
          maxLength={128}
          autoComplete="off"
          required
        />
        {options.charsets.length > 0 && (
          <NativeSelect
            label={t(`migrate.database.${engine === 'postgresql' ? 'encoding' : 'charset'}`)}
            value={text.charset}
            onChange={(event) => {
              const charset = event.currentTarget.value;
              setText({ charset, collation: defaultCollation(options, charset) });
            }}
            data={options.charsets}
          />
        )}
        <Select
          label={t('migrate.database.collation')}
          description={t('migrate.database.collationHint')}
          value={text.collation || null}
          onChange={(collation) => setText({ ...text, collation: collation ?? '' })}
          data={[...new Set(collationsOf(options, text.charset).map((c) => c.name))]}
          limit={COLLATION_LIMIT}
          nothingFoundMessage={t('migrate.database.noCollation')}
          searchable
          clearable
        />
        {planCharset && options.charsets.length > 0 && !sameText(planCharset, text.charset) && (
          <Text size="sm" c="orange">
            {t('migrate.database.differs', { plan: planCharset, database: text.charset })}
          </Text>
        )}
        <Text size="sm" c="dimmed">
          {t('migrate.database.createHint')}
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={!valid || denied} loading={create.isPending}>
            {t('migrate.database.submit')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}
