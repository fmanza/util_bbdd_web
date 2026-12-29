import {
  Button,
  Group,
  NativeSelect,
  NumberInput,
  Select,
  Stack,
  Switch,
  Text,
  TextInput,
} from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Modal } from '../../components/Modal';
import { useMe } from '../auth/useAuth';
import {
  type Schedule,
  type ScheduleKind,
  type ScheduleSpec,
  useDeleteSchedule,
  useSaveSchedule,
} from './useSchedules';

const KINDS: readonly ScheduleKind[] = ['daily', 'weekly', 'monthly'];
const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;

/** Zonas del navegador más UTC (que no siempre está en la lista) y la que ya tenga la programación. */
function timezones(current: string): string[] {
  return [...new Set(['UTC', current, ...Intl.supportedValuesOf('timeZone')])].sort();
}

/** Programar una ejecución guardada (M3), cambiar su programación o quitarla. */
export function ScheduleModal({
  projectId,
  preset,
  schedule,
  onClose,
}: {
  projectId: number;
  preset: { id: number; name: string };
  schedule: Schedule | undefined;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const save = useSaveSchedule(projectId);
  const remove = useDeleteSchedule(projectId);
  const [kind, setKind] = useState<ScheduleKind>(schedule?.spec.kind ?? 'daily');
  const [time, setTime] = useState(schedule?.spec.time ?? '03:00');
  const [weekday, setWeekday] = useState(schedule?.spec.weekday ?? 0);
  const [day, setDay] = useState<number | string>(schedule?.spec.day ?? 1);
  const [timezone, setTimezone] = useState(
    schedule?.spec.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone,
  );
  const [enabled, setEnabled] = useState(schedule?.enabled ?? true);
  const [removing, setRemoving] = useState(false);
  const ready = time !== '' && (kind !== 'monthly' || typeof day === 'number');

  const submit = () => {
    const spec: ScheduleSpec = {
      kind,
      time,
      timezone,
      ...(kind === 'weekly' ? { weekday } : {}),
      ...(kind === 'monthly' ? { day: Number(day) } : {}),
    };
    save.mutate({ id: schedule?.id ?? null, presetId: preset.id, spec, enabled }, { onSuccess: onClose });
  };

  if (removing && schedule) {
    return (
      <Modal opened onClose={onClose} title={t('schedules.remove')}>
        <Stack>
          {remove.isError && <ErrorAlert error={remove.error} />}
          <Text>{t('schedules.removeBody', { name: preset.name })}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setRemoving(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              loading={remove.isPending}
              onClick={() => remove.mutate(schedule.id, { onSuccess: onClose })}
            >
              {t('schedules.remove')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    );
  }

  return (
    <Modal opened onClose={onClose} title={t('schedules.title', { name: preset.name })}>
      <Stack>
        <Text size="sm" c="dimmed">
          {t('schedules.intro')}
        </Text>
        {save.isError && <ErrorAlert error={save.error} />}
        <NativeSelect
          label={t('schedules.kind')}
          data={KINDS.map((value) => ({ value, label: t(`schedules.kinds.${value}`) }))}
          value={kind}
          onChange={(event) => setKind(event.currentTarget.value as ScheduleKind)}
          data-autofocus
        />
        {kind === 'weekly' && (
          <NativeSelect
            label={t('schedules.weekday')}
            data={WEEKDAYS.map((value) => ({
              value: String(value),
              label: t(`schedules.weekdays.${value}`),
            }))}
            value={String(weekday)}
            onChange={(event) => setWeekday(Number(event.currentTarget.value))}
          />
        )}
        {kind === 'monthly' && (
          <NumberInput
            label={t('schedules.day')}
            description={t('schedules.dayHelp')}
            min={1}
            max={31}
            allowDecimal={false}
            clampBehavior="strict"
            value={day}
            onChange={setDay}
          />
        )}
        <TextInput
          type="time"
          label={t('schedules.time')}
          value={time}
          onChange={(event) => setTime(event.currentTarget.value.slice(0, 5))}
        />
        <Select
          label={t('schedules.timezone')}
          data={timezones(timezone)}
          value={timezone}
          onChange={(value) => value && setTimezone(value)}
          searchable
          allowDeselect={false}
          limit={50}
          nothingFoundMessage={t('schedules.noTimezone')}
        />
        <Switch
          label={t('schedules.enabled')}
          checked={enabled}
          onChange={(event) => setEnabled(event.currentTarget.checked)}
        />
        {schedule && (
          <Text size="xs" c="dimmed">
            {schedule.owner === me?.username
              ? t('schedules.ownerSelf')
              : t('schedules.owner', { name: schedule.owner })}
          </Text>
        )}
        <Group justify="space-between">
          {schedule ? (
            <Button color="red" variant="light" onClick={() => setRemoving(true)}>
              {t('schedules.remove')}
            </Button>
          ) : (
            <span />
          )}
          <Group>
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button disabled={!ready} loading={save.isPending} onClick={submit}>
              {t('common.save')}
            </Button>
          </Group>
        </Group>
      </Stack>
    </Modal>
  );
}
