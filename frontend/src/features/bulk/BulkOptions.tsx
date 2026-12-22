import { Group, Switch } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import type { BulkOptionChange, BulkOptionsState } from './bulkOptionsState';

interface Props {
  options: BulkOptionsState;
  onChange: (change: BulkOptionChange) => void;
  insert: boolean;
  postgres: boolean;
}

/** Interruptores de la carga; los de insert solo con esa operación y `override_identity` solo en PostgreSQL. */
export function BulkOptions({ options, onChange, insert, postgres }: Props) {
  const { t } = useTranslation();
  const toggle = (option: keyof BulkOptionsState, label: string, hint?: string) => (
    <Switch
      label={t(`bulk.form.${label}`)}
      description={hint ? t(`bulk.form.${hint}`) : undefined}
      checked={options[option]}
      onChange={(event) => onChange({ option, value: event.currentTarget.checked })}
    />
  );
  return (
    <Group>
      {toggle('isolate', 'isolate')}
      {toggle('parallel', 'parallel', 'parallelHint')}
      {toggle('verifyCounts', 'verifyCounts', 'verifyCountsHint')}
      {toggle('utcDates', 'utcDates', 'utcDatesHint')}
      {insert && toggle('disableIndexes', 'disableIndexes', 'disableIndexesHint')}
      {insert && toggle('syncPk', 'syncPk', 'syncPkHint')}
      {insert && toggle('excludePk', 'excludePk', 'excludePkHint')}
      {insert && postgres && toggle('overrideIdentity', 'overrideIdentity', 'overrideIdentityHint')}
    </Group>
  );
}
