import {
  Alert,
  Button,
  Checkbox,
  Code,
  CopyButton,
  Group,
  Modal,
  NumberInput,
  PasswordInput,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';
import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { SCOPES, type TokenScope, useCreateToken } from './useTokens';

/** Crear un token de API y, después, enseñar su secreto: es la única vez que se ve. */
export function CreateTokenModal({ maxDays, onClose }: { maxDays: number; onClose: () => void }) {
  const { t } = useTranslation();
  const create = useCreateToken();
  const [name, setName] = useState('');
  const [scopes, setScopes] = useState<string[]>(['runs:read']);
  const [days, setDays] = useState<number | string>(90);
  const [password, setPassword] = useState('');
  const secret = create.data?.token;

  if (secret) {
    return (
      <Modal
        opened
        onClose={onClose}
        title={t('tokens.createdTitle')}
        closeOnClickOutside={false}
        closeOnEscape={false}
        withCloseButton={false}
      >
        <Stack>
          <Alert color="yellow">{t('tokens.createdBody')}</Alert>
          <Code
            block

            style={{ overflowWrap: 'anywhere', whiteSpace: 'pre-wrap' }}
          >
            {secret}
          </Code>
          <Group justify="flex-end">
            <CopyButton value={secret}>
              {({ copied, copy }) => (
                <Button variant="light" onClick={copy}>
                  {copied ? t('tokens.copied') : t('tokens.copy')}
                </Button>
              )}
            </CopyButton>
            <Button onClick={onClose}>{t('tokens.done')}</Button>
          </Group>
        </Stack>
      </Modal>
    );
  }

  const ready = name.trim() !== '' && scopes.length > 0 && typeof days === 'number' && password !== '';
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (ready)
      create.mutate({
        name: name.trim(),
        scopes: scopes as TokenScope[],
        expires_in_days: days,
        current_password: password,
      });
  };
  return (
    <Modal opened onClose={onClose} title={t('tokens.new')}>
      <form onSubmit={submit}>
        <Stack>
          {create.isError && <ErrorAlert error={create.error} />}
          <TextInput
            label={t('tokens.name')}
            description={t('tokens.nameHelp')}
            maxLength={64}
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
            data-autofocus
          />
          <Checkbox.Group label={t('tokens.scopes')} value={scopes} onChange={setScopes}>
            <Stack gap="xs" mt="xs">
              {SCOPES.map((scope) => (
                <Checkbox
                  key={scope}
                  value={scope}
                  label={t(`tokens.scope.${scope.replace(':', '_')}.label`)}
                  description={t(`tokens.scope.${scope.replace(':', '_')}.hint`)}
                />
              ))}
            </Stack>
          </Checkbox.Group>
          <NumberInput
            label={t('tokens.days')}
            description={t('tokens.daysHelp', { max: maxDays })}
            min={1}
            max={maxDays}
            allowDecimal={false}
            clampBehavior="strict"
            value={days}
            onChange={setDays}
          />
          <PasswordInput
            label={t('tokens.password')}
            description={t('tokens.passwordHelp')}
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.currentTarget.value)}
          />
          <Text size="sm" c="dimmed">
            {t('tokens.limits')}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" disabled={!ready} loading={create.isPending}>
              {t('tokens.create')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
