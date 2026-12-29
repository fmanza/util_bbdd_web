import { Alert, Anchor, Button, Group, Stack, Text, TextInput } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { isApiError } from '../../../api/client';
import { ErrorAlert } from '../../../components/ErrorAlert';
import { Loading } from '../../../components/Loading';
import { Modal } from '../../../components/Modal';
import { operationTopic } from '../../../help/helpMap';
import { can, useMe } from '../../auth/useAuth';
import { ExcelBook, ExcelMissing } from '../results/ExcelBook';
import { ResultSection } from '../results/ResultSection';
import { isActive, type RunDetail, useLaunchRun } from '../useRuns';
import { UndoObjects } from './ReportChecks';
import { useUndoReport } from './useMigrate';

/** Motivo por el que no puede borrar (la API lo vuelve a comprobar), o `null`. */
function useUndoReason(run: RunDetail): string | null {
  const { t } = useTranslation();
  const { data: me } = useMe();
  if (!can(me, 'ddl.apply')) return t('migrate.undo.noPermission');
  return run.my_role === 'owner' ? null : t('migrate.undo.ownerOnly');
}

/**
 * «Borrar lo creado» de una aplicación fallida o cancelada (3.15.0): lanza una comprobación que no borra nada; se
 * confirma desde ella.
 */
export function UndoLauncher({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const launch = useLaunchRun(run.project_id);
  const reason = useUndoReason(run);
  return (
    <Alert color="blue" title={t('migrate.undo.offerTitle')}>
      <Stack gap="xs">
        <Text size="sm">{t('migrate.undo.offer')}</Text>
        {launch.isError && <ErrorAlert error={launch.error} />}
        {reason ? (
          <Text size="sm" c="dimmed">
            {reason}
          </Text>
        ) : (
          <Group>
            <Button
              color="red"
              variant="light"
              loading={launch.isPending}
              onClick={() =>
                launch.mutate(
                  { operation: 'migrate_undo', params: { apply_run: run.id, mode: 'dry_run' } },
                  { onSuccess: (created) => void navigate(`/runs/${created.id}`) },
                )
              }
            >
              {t('migrate.undo.open')}
            </Button>
          </Group>
        )}
      </Stack>
    </Alert>
  );
}

/** Resultado de `migrate_undo`: qué se borraría o se borró; desde la comprobación se confirma el borrado. */
export function UndoReportView({ run }: { run: RunDetail }) {
  const { t } = useTranslation();
  const finished = !isActive(run.status) && run.status !== 'purged';
  const report = useUndoReport(run.id, finished);
  const mode = String(run.params['mode']);
  const ready = mode === 'dry_run' && run.status === 'succeeded';
  return (
    <ResultSection
      id="run-undo-report"
      help={operationTopic('migrate_undo')}
      title={t(`migrate.undo.title.${mode}`)}
      actions={
        <>
          <Anchor component={Link} to={`/runs/${String(run.params['apply_run'])}`} size="sm">
            {t('migrate.undo.applyRun')}
          </Anchor>
          <ExcelBook run={run} content="undo" primary />
        </>
      }
    >
      {!finished && (
        <Text size="sm" c="dimmed">
          {t('migrate.report.pending')}
        </Text>
      )}
      {report.isPending && finished && <Loading size="sm" />}
      {report.isError && !isApiError(report.error, 404) && <ErrorAlert error={report.error} />}
      {report.data && (
        <Stack>
          {report.data.confirm_text && (
            <Text size="sm">{t('migrate.report.target', { target: report.data.confirm_text })}</Text>
          )}
          <ExcelMissing excel={report.data.excel} />
          <UndoObjects report={report.data} runId={run.id} />
          {ready && report.data.undone.length === 0 && (
            <Text size="sm" c="dimmed">
              {t('migrate.undo.nothing')}
            </Text>
          )}
          {ready && report.data.undone.length > 0 && report.data.confirm_text && (
            <ConfirmUndo run={run} count={report.data.undone.length} confirmText={report.data.confirm_text} />
          )}
        </Stack>
      )}
    </ResultSection>
  );
}

function ConfirmUndo({ run, count, confirmText }: { run: RunDetail; count: number; confirmText: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const launch = useLaunchRun(run.project_id);
  const reason = useUndoReason(run);
  const [opened, setOpened] = useState(false);
  const [typed, setTyped] = useState('');
  const close = () => {
    setOpened(false);
    setTyped('');
    launch.reset();
  };
  if (reason) {
    return (
      <Text size="sm" c="dimmed">
        {reason}
      </Text>
    );
  }
  return (
    <>
      <Group>
        <Button color="red" onClick={() => setOpened(true)}>
          {t('migrate.undo.drop', { count })}
        </Button>
        <Text size="xs" c="dimmed">
          {t('migrate.undo.validFor')}
        </Text>
      </Group>
      <Modal opened={opened} onClose={close} title={t('migrate.undo.confirmTitle')}>
        <Stack>
          {launch.isError && <ErrorAlert error={launch.error} />}
          <Text size="sm">{t('migrate.undo.confirmBody', { count, target: confirmText })}</Text>
          <TextInput
            label={t('migrate.apply.typeAlias', { alias: confirmText })}
            value={typed}
            onChange={(event) => setTyped(event.currentTarget.value)}
            autoComplete="off"
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              disabled={typed !== confirmText}
              loading={launch.isPending}
              onClick={() =>
                launch.mutate(
                  {
                    operation: 'migrate_undo',
                    params: {
                      apply_run: String(run.params['apply_run']),
                      mode: 'apply',
                      dry_run_run: run.id,
                      confirm: typed,
                    },
                  },
                  { onSuccess: (created) => void navigate(`/runs/${created.id}`) },
                )
              }
            >
              {t('migrate.undo.submit')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
