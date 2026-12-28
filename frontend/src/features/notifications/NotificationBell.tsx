import {
  ActionIcon,
  Anchor,
  Badge,
  Button,
  Group,
  Indicator,
  NativeSelect,
  Popover,
  Stack,
  Text,
  VisuallyHidden,
} from '@mantine/core';
import { IconBell } from '@tabler/icons-react';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { formatDateTime, formatDuration } from '../../components/format';
import { useMe } from '../auth/useAuth';
import { useOperations } from '../runs/useRuns';
import {
  type Notification,
  type NotifyRuns,
  useMarkRead,
  useNotifications,
  useUnreadCount,
  useUpdateNotifyRuns,
} from './useNotifications';

const PREFERENCES: readonly NotifyRuns[] = ['long', 'all', 'none'];
const STATUS_COLOR: Record<string, string> = { succeeded: 'green', failed: 'red', cancelled: 'orange' };

/** Una programación que se desactivó sola tras varios lanzamientos fallidos (M3). */
function ScheduleItem({ item, onOpen }: { item: Notification; onOpen: (item: Notification) => void }) {
  const { t } = useTranslation();
  const params = item.params as { preset_name?: string; project_id?: number; project_name?: string };
  return (
    <Stack gap={2} component="li">
      <Anchor
        component={Link}
        to={`/projects/${params.project_id}?tab=presets`}
        onClick={() => onOpen(item)}
        size="sm"
        fw={item.read_at ? 400 : 600}
      >
        {t('notifications.scheduleDisabled', { name: params.preset_name })}
      </Anchor>
      <Text size="xs" c="dimmed">
        {params.project_name} · {formatDateTime(item.created_at)}
        {item.read_at ? '' : ` · ${t('notifications.unreadMark')}`}
      </Text>
    </Stack>
  );
}

function Item({ item, onOpen }: { item: Notification; onOpen: (item: Notification) => void }) {
  const { t } = useTranslation();
  const operations = useOperations();
  const params = item.params as {
    operation?: string;
    project_name?: string;
    status?: string;
    duration_seconds?: number | null;
  };
  const operation =
    operations.data?.find((op) => op.name === params.operation)?.title ?? params.operation ?? '';
  const status = params.status ?? '';
  const text = (
    <Text size="sm" fw={item.read_at ? 400 : 600}>
      {operation}
    </Text>
  );
  return (
    <Stack gap={2} component="li">
      <Group gap="xs" justify="space-between" wrap="nowrap">
        {item.run_id ? (
          <Anchor component={Link} to={`/runs/${item.run_id}`} onClick={() => onOpen(item)}>
            {text}
          </Anchor>
        ) : (
          text
        )}
        <Badge size="sm" variant="light" color={STATUS_COLOR[status] ?? 'gray'}>
          {t(`notifications.status.${status}`, { defaultValue: status })}
        </Badge>
      </Group>
      <Text size="xs" c="dimmed">
        {params.project_name} · {formatDateTime(item.created_at)}
        {params.duration_seconds != null ? ` · ${formatDuration(params.duration_seconds)}` : ''}
        {item.read_at ? '' : ` · ${t('notifications.unreadMark')}`}
      </Text>
    </Stack>
  );
}

/** Campana de la cabecera (M5): ejecuciones propias que terminaron, según la preferencia `notify_runs`. */
export function NotificationBell() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const [opened, setOpened] = useState(false);
  const titleId = useId();
  const count = useUnreadCount(Boolean(me));
  const list = useNotifications(opened);
  const markRead = useMarkRead();
  const preference = useUpdateNotifyRuns();

  if (!me) return null;
  const unread = count.data ?? 0;
  const label = unread > 0 ? t('notifications.labelUnread', { count: unread }) : t('notifications.label');
  const open = (item: Notification) => {
    if (!item.read_at) markRead.mutate({ ids: [item.id], all: false });
    setOpened(false);
  };

  return (
    <>
      {/* Anuncia los cambios del recuento sin mover el foco (WCAG 4.1.3); sin `role="status"`, que ya usan las
        pantallas para sus propios avisos. */}
      <VisuallyHidden aria-live="polite">{unread > 0 ? label : ''}</VisuallyHidden>
      <Popover
        opened={opened}
        onChange={setOpened}
        position="bottom-end"
        width={360}
        withinPortal
        trapFocus
        returnFocus
      >
        {/* El `Target` pone `aria-expanded` y `aria-haspopup` en su hijo: el botón, no el contenedor del recuento. */}
        <Indicator label={unread > 99 ? '99+' : unread} size={16} disabled={unread === 0} offset={6}>
          <Popover.Target>
            <ActionIcon
              variant="subtle"
              color="gray"
              size="lg"
              aria-label={label}
              onClick={() => setOpened((o) => !o)}
            >
              <IconBell size={20} stroke={1.6} aria-hidden />
            </ActionIcon>
          </Popover.Target>
        </Indicator>
        <Popover.Dropdown role="dialog" aria-labelledby={titleId}>
          <Stack gap="sm">
            <Group justify="space-between">
              <Text fw={600} id={titleId}>
                {t('notifications.title')}
              </Text>
              <Button
                size="xs"
                variant="subtle"
                disabled={unread === 0}
                loading={markRead.isPending}
                onClick={() => markRead.mutate({ all: true })}
              >
                {t('notifications.markAll')}
              </Button>
            </Group>
            {list.isPending && <Loading size="sm" />}
            {list.isError && <ErrorAlert error={list.error} />}
            {markRead.isError && <ErrorAlert error={markRead.error} />}
            {list.data &&
              (list.data.items.length === 0 ? (
                <Text size="sm" c="dimmed">
                  {t('notifications.empty')}
                </Text>
              ) : (
                <Stack
                  gap="sm"
                  component="ul"
                  style={{ listStyle: 'none', padding: 0, margin: 0, maxHeight: 360, overflowY: 'auto' }}
                >
                  {list.data.items.map((item) =>
                    item.kind === 'schedule_disabled' ? (
                      <ScheduleItem key={item.id} item={item} onOpen={open} />
                    ) : (
                      <Item key={item.id} item={item} onOpen={open} />
                    ),
                  )}
                </Stack>
              ))}
            <NativeSelect
              size="xs"
              label={t('notifications.preference')}
              data={PREFERENCES.map((value) => ({ value, label: t(`notifications.notify.${value}`) }))}
              value={me.notify_runs}
              disabled={preference.isPending}
              onChange={(event) => preference.mutate(event.currentTarget.value as NotifyRuns)}
            />
            {preference.isError && <ErrorAlert error={preference.error} />}
          </Stack>
        </Popover.Dropdown>
      </Popover>
    </>
  );
}
