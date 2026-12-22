import { Anchor, Badge, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { formatDateTime } from '../../components/format';
import { NO_CLIP_BADGE } from '../runs/results/badges';
import type { Schedule } from './useSchedules';

/** Celda «Programación»: periodicidad, próximo lanzamiento, el último y, si no se lanzó, por qué (o a qué espera). */
export function ScheduleSummary({ schedule }: { schedule: Schedule | undefined }) {
  const { t } = useTranslation();
  if (!schedule) {
    return (
      <Text size="sm" c="dimmed">
        {t('schedules.none')}
      </Text>
    );
  }
  const { spec } = schedule;
  return (
    <Stack gap={2} align="flex-start">
      <Text size="sm">
        {t(`schedules.summary.${spec.kind}`, {
          time: spec.time,
          weekday: spec.weekday == null ? '' : t(`schedules.weekdays.${spec.weekday}`),
          day: spec.day,
        })}{' '}
        ({spec.timezone})
      </Text>
      {schedule.next_run_at ? (
        <Text size="xs" c="dimmed">
          {t('schedules.next', { date: formatDateTime(schedule.next_run_at) })}
        </Text>
      ) : (
        <Badge variant="light" color="gray" {...NO_CLIP_BADGE}>
          {t('schedules.disabled')}
        </Badge>
      )}
      {schedule.last_run_id && schedule.last_run_at && (
        <Anchor size="xs" component={Link} to={`/runs/${schedule.last_run_id}`}>
          {t('schedules.last', { date: formatDateTime(schedule.last_run_at) })}
        </Anchor>
      )}
      {schedule.last_error && <Text size="xs">{schedule.last_error}</Text>}
    </Stack>
  );
}
