import {
  Accordion,
  Alert,
  Anchor,
  Button,
  Center,
  Fieldset,
  Group,
  Input,
  PasswordInput,
  SegmentedControl,
  Select,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core';
import { useMemo } from 'react';
import { Controller, type UseFormReturn, useForm, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';

import { PageTitle } from '../../components/PageTitle';
import { PageError } from '../../components/PageError';
import { isApiError } from '../../api/client';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { zodResolver } from '../../components/zodResolver';
import { can, useMe } from '../auth/useAuth';
import { type EngineDetail, type EngineParam, useEngine, useEngines } from '../engines/useEngines';
import {
  blockedOptions,
  buildConnectionSchema,
  type ConnectionFormOutput,
  type ConnectionFormValues,
  defaultChoice,
  editableParams,
  hiddenParams,
  isPrimary,
  oneOfRules,
  toFormValue,
} from './connectionSchema';
import { copyName } from './copyConnection';
import {
  type ConnectionInfo,
  OPTIONS_PAGE_SIZE,
  useConnection,
  useConnections,
  useCreateConnection,
  useUpdateConnection,
} from './useConnections';

type Form = UseFormReturn<ConnectionFormValues, unknown, ConnectionFormOutput>;

function ParamField({ param, form, blocked }: { param: EngineParam; form: Form; blocked: Set<string> }) {
  const { t } = useTranslation();
  const name = `params.${param.name}` as const;
  const error = form.formState.errors.params?.[param.name]?.message;
  const defaultHint =
    param.default === undefined || param.default === null || param.default === ''
      ? undefined
      : t('connections.form.default', { value: String(param.default) });
  const unit = param.unit
    ? t(`connections.form.units.${param.unit}`, { defaultValue: param.unit })
    : undefined;
  const description = [
    param.help,
    unit && t('connections.form.unit', { unit }),
    param.kind === 'path' ? t('connections.form.pathHint') : undefined,
    `(${param.name})`,
  ]
    .filter(Boolean)
    .join(' ');
  const common = { label: param.label || param.name, description, required: param.required, error };
  const unitShort = param.unit
    ? t(`connections.form.unitShort.${param.unit}`, { defaultValue: param.unit })
    : '';

  return (
    <Controller
      control={form.control}
      name={name}
      render={({ field }) => {
        const value = field.value ?? '';
        if (param.type === 'boolean' || param.options) {
          const options = param.options ?? [
            { value: 'true', label: t('common.yes') },
            { value: 'false', label: t('common.no') },
          ];
          return (
            <Select
              {...common}
              data={[
                { value: '', label: defaultHint ?? t('connections.form.unset') },
                ...options
                  .filter((option) => option.value !== '' && !blocked.has(option.value.toLowerCase()))
                  .map((option) => ({ value: option.value, label: option.label })),
              ]}
              value={value}
              onChange={(next) => field.onChange(next ?? '')}
              onBlur={field.onBlur}
              allowDeselect={false}
            />
          );
        }
        if (param.type === 'object') {
          return (
            <Textarea
              {...common}
              autosize
              minRows={2}
              placeholder="{}"
              value={value}
              onChange={field.onChange}
              onBlur={field.onBlur}
            />
          );
        }
        return (
          <TextInput
            {...common}
            inputMode={param.type === 'integer' || param.type === 'float' ? 'numeric' : undefined}
            placeholder={defaultHint}
            rightSection={
              unitShort ? (
                <Text size="xs" c="dimmed" aria-hidden>
                  {unitShort}
                </Text>
              ) : undefined
            }
            rightSectionWidth={unitShort ? 56 : undefined}
            autoComplete="off"
            value={value}
            onChange={field.onChange}
            onBlur={field.onBlur}
          />
        );
      }}
    />
  );
}

/** Grupos del formulario en el orden de util_bbdd; un grupo que no venga en `groups` va al final con su código. La
 * contraseña (`secret`) se pinta en `auth` aunque no sea editable como parámetro. */
function paramGroups(engine: EngineDetail, params: EngineParam[]): EngineDetail['groups'] {
  const known = new Set(engine.groups.map((group) => group.code));
  const used = [...params, ...engine.params.filter((p) => p.kind === 'secret')].map((p) => p.group);
  const extra = [...new Set(used)].filter((code) => !known.has(code));
  return [...engine.groups, ...extra.map((code) => ({ code, label: code }))];
}

/** Copia: nombre propuesto, descripción y parámetros de la original; sin contraseña, solo lectura y privada. */
interface CopySource {
  connection: ConnectionInfo;
  name: string;
}

function defaults(
  engine: EngineDetail,
  connection: ConnectionInfo | undefined,
  copy: CopySource | undefined,
): ConnectionFormValues {
  const base = connection ?? copy?.connection;
  const stored = (base?.params ?? {}) as Record<string, unknown>;
  return {
    name: copy ? copy.name : (connection?.name ?? ''),
    description: base?.description ?? '',
    password: '',
    read_only: connection?.read_only ?? true,
    visibility: connection?.visibility ?? 'private',
    params: Object.fromEntries(editableParams(engine).map((p) => [p.name, toFormValue(p, stored[p.name])])),
    choices: Object.fromEntries(
      oneOfRules(engine).map(({ key, rule }) => [key, defaultChoice(engine, rule, stored)]),
    ),
  };
}

interface ConnectionFormProps {
  engine: EngineDetail;
  connection?: ConnectionInfo;
  copy?: CopySource;
}

function ConnectionForm({ engine, connection, copy }: ConnectionFormProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: me } = useMe();
  const create = useCreateConnection();
  const update = useUpdateConnection(connection?.id ?? 0);
  const mutation = connection ? update : create;
  const schema = useMemo(
    () => buildConnectionSchema(engine, t, { hasStoredPassword: connection?.has_password ?? false }),
    [engine, t, connection?.has_password],
  );
  const form = useForm<ConnectionFormValues, unknown, ConnectionFormOutput>({
    resolver: zodResolver(schema),
    defaultValues: defaults(engine, connection, copy),
  });
  const params = editableParams(engine);
  const hasPasswordParam = engine.params.some((p) => p.kind === 'secret');
  const passwordGroup = engine.params.find((p) => p.kind === 'secret')?.group;
  const values = useWatch({ control: form.control, name: 'params' });
  const choices = useWatch({ control: form.control, name: 'choices' });
  const hidden = hiddenParams(engine, values, choices);
  const groups = paramGroups(engine, params);
  const choiceRules = oneOfRules(engine);

  const onError = (error: unknown) => {
    if (!isApiError(error)) return;
    for (const fieldError of error.problem.errors ?? []) {
      const [, first, second] = fieldError.loc;
      if (first === 'params' && typeof second === 'string') {
        form.setError(`params.${second}`, { message: fieldError.msg });
      } else if (first === 'name' || first === 'description' || first === 'password') {
        form.setError(first, { message: fieldError.msg });
      }
    }
  };

  const onSubmit = form.handleSubmit((values) => {
    const body = {
      name: values.name,
      description: values.description,
      params: values.params,
      read_only: values.read_only,
      ...(values.password ? { password: values.password } : {}),
    };
    const onSuccess = (saved: ConnectionInfo) => void navigate(`/connections/${saved.id}`);
    if (connection) {
      // Sin permiso para compartir, el campo no se ve: no se envía y la visibilidad queda como estaba.
      const visibility = can(me, 'connections.share') ? { visibility: values.visibility } : {};
      update.mutate({ ...body, ...visibility }, { onSuccess, onError });
    } else {
      create.mutate(
        { ...body, visibility: values.visibility, db_type: engine.db_type },
        { onSuccess, onError },
      );
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate>
      <Stack maw={720}>
        {mutation.isError && <ErrorAlert error={mutation.error} />}
        {copy && (
          <Alert
            color="blue"
            role="status"
            title={t('connections.copy.noticeTitle', { name: copy.connection.name })}
          >
            {hasPasswordParam ? t('connections.copy.noticePassword') : t('connections.copy.notice')}
          </Alert>
        )}
        <Controller
          control={form.control}
          name="name"
          render={({ field }) => (
            <TextInput
              {...field}
              label={t('connections.form.name')}
              required
              error={form.formState.errors.name?.message}
            />
          )}
        />
        <Controller
          control={form.control}
          name="description"
          render={({ field }) => (
            <Textarea
              {...field}
              label={t('connections.form.description')}
              autosize
              minRows={1}
              error={form.formState.errors.description?.message}
            />
          )}
        />
        <Title order={3} size="h4">
          {t('connections.form.params', { engine: engine.name })}
        </Title>
        {groups.map((group) => {
          const visible = params.filter((p) => p.group === group.code && !hidden.has(p.name));
          const basic = visible.filter(isPrimary);
          const advanced = visible.filter((p) => !isPrimary(p));
          const selectors = choiceRules.filter(({ rule }) =>
            rule.params.some((name) => params.find((p) => p.name === name)?.group === group.code),
          );
          const withPassword = group.code === passwordGroup;
          if (basic.length + advanced.length + selectors.length === 0 && !withPassword) return null;
          return (
            <Fieldset
              key={group.code}
              legend={t(`connections.form.groups.${group.code}`, { defaultValue: group.label })}
            >
              <Stack>
                {selectors.map(({ key, rule }) => (
                  <Controller
                    key={key}
                    control={form.control}
                    name={`choices.${key}`}
                    render={({ field }) => (
                      <Input.Wrapper label={t('connections.form.oneOf')}>
                        <SegmentedControl
                          fullWidth
                          value={field.value}
                          onChange={field.onChange}
                          data={rule.params.map((name) => ({
                            value: name,
                            label: params.find((p) => p.name === name)?.label || name,
                          }))}
                        />
                      </Input.Wrapper>
                    )}
                  />
                ))}
                {basic.map((param) => (
                  <ParamField
                    key={param.name}
                    param={param}
                    form={form}
                    blocked={blockedOptions(engine, param.name, values)}
                  />
                ))}
                {withPassword && (
                  <Controller
                    control={form.control}
                    name="password"
                    render={({ field }) => (
                      <PasswordInput
                        {...field}
                        label={t('connections.form.password')}
                        description={
                          connection?.has_password
                            ? t('connections.form.passwordKeep')
                            : t('connections.form.passwordHint')
                        }
                        autoComplete="new-password"
                        required={
                          engine.params.some((p) => p.kind === 'secret' && p.required) &&
                          !connection?.has_password
                        }
                        error={form.formState.errors.password?.message}
                        aria-invalid={Boolean(form.formState.errors.password?.message)}
                      />
                    )}
                  />
                )}
                {advanced.length > 0 && (
                  <Accordion variant="separated">
                    <Accordion.Item value="advanced">
                      <Accordion.Control>
                        {t('connections.form.advanced', { count: advanced.length })}
                      </Accordion.Control>
                      <Accordion.Panel>
                        <Stack>
                          {advanced.map((param) => (
                            <ParamField
                              key={param.name}
                              param={param}
                              form={form}
                              blocked={blockedOptions(engine, param.name, values)}
                            />
                          ))}
                        </Stack>
                      </Accordion.Panel>
                    </Accordion.Item>
                  </Accordion>
                )}
              </Stack>
            </Fieldset>
          );
        })}
        <Controller
          control={form.control}
          name="read_only"
          render={({ field }) => (
            <Switch
              label={t('connections.form.readOnly')}
              description={t('connections.form.readOnlyHint')}
              checked={field.value}
              onChange={(event) => field.onChange(event.currentTarget.checked)}
            />
          )}
        />
        {can(me, 'connections.share') && (
          <Controller
            control={form.control}
            name="visibility"
            render={({ field }) => (
              <Select
                label={t('connections.form.visibility')}
                description={t('connections.form.visibilityHint')}
                data={[
                  { value: 'private', label: t('connections.visibility.private') },
                  { value: 'shared', label: t('connections.visibility.shared') },
                ]}
                value={field.value}
                onChange={(next) => field.onChange(next === 'shared' ? 'shared' : 'private')}
                allowDeselect={false}
              />
            )}
          />
        )}
        <Group justify="flex-end">
          <Button
            variant="default"
            onClick={() => {
              const back = connection ?? copy?.connection;
              void navigate(back ? `/connections/${back.id}` : '/connections');
            }}
          >
            {t('common.cancel')}
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            {connection ? t('common.save') : t('connections.create')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

/**
 * Copia (`/connections/new?copy_from=<id>`): el alta rellena con la original (ver `defaults`). La contraseña no se
 * copia nunca; la copia se guarda con el alta normal (`POST /connections`), que valida todo de nuevo.
 */
function CopyConnectionPage({ sourceId }: { sourceId: number }) {
  const { t } = useTranslation();
  const source = useConnection(sourceId);
  const engine = useEngine(source.data?.db_type);
  const { data: me } = useMe();
  // Nombres ocupados: solo con la original cargada, y sin datos de una búsqueda anterior (placeholderData).
  const own = useConnections(
    { q: source.data?.name ?? '', page: 1, sort: null },
    OPTIONS_PAGE_SIZE,
    source.data !== undefined,
  );
  const invalidId = !Number.isInteger(sourceId) || sourceId <= 0;

  if (invalidId || source.isError) {
    return (
      <Stack>
        <PageTitle>{t('connections.newTitle')}</PageTitle>
        {invalidId ? (
          <Alert color="red" role="alert" title={t('connections.copy.invalidSource')} />
        ) : (
          <ErrorAlert error={source.error} />
        )}
        <Text>
          <Anchor component={Link} to="/connections/new">
            {t('connections.copy.startEmpty')}
          </Anchor>
        </Text>
      </Stack>
    );
  }
  if (engine.isError) return <PageError title={t('connections.newTitle')} error={engine.error} />;
  if (!source.data || !engine.data || !me || own.isPending || own.isPlaceholderData) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  const taken = new Set((own.data?.items ?? []).filter((c) => c.owner_id === me.id).map((c) => c.name));
  const name = copyName(source.data.name, taken, t('connections.copy.suffix'));
  return (
    <Stack>
      <PageTitle>{t('connections.copy.title', { name: source.data.name })}</PageTitle>
      <ConnectionForm engine={engine.data} copy={{ connection: source.data, name }} />
    </Stack>
  );
}

/** Alta (`/connections/new?db_type=…`): primero se elige el motor; el formulario se genera desde su ficha. */
export function NewConnectionPage() {
  const [searchParams] = useSearchParams();
  const copyFrom = searchParams.get('copy_from');
  if (copyFrom) return <CopyConnectionPage key={copyFrom} sourceId={Number(copyFrom)} />;
  return <EmptyConnectionPage />;
}

function EmptyConnectionPage() {
  const { t } = useTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const dbType = searchParams.get('db_type');
  const engines = useEngines();
  const engine = useEngine(dbType);

  return (
    <Stack>
      <PageTitle>{t('connections.newTitle')}</PageTitle>
      {engines.isError && <ErrorAlert error={engines.error} />}
      <Select
        label={t('connections.form.engine')}
        placeholder={t('connections.form.enginePlaceholder')}
        data={(engines.data ?? []).map((e) => ({ value: e.db_type, label: e.name }))}
        value={dbType}
        onChange={(next) => setSearchParams(next ? { db_type: next } : {}, { replace: true })}
        maw={360}
        allowDeselect={false}
        required
      />
      {dbType && engine.isPending && (
        <Center>
          <Loading />
        </Center>
      )}
      {engine.isError && <ErrorAlert error={engine.error} />}
      {engine.data && <ConnectionForm key={engine.data.db_type} engine={engine.data} />}
      {!dbType && <Text c="dimmed">{t('connections.form.chooseEngine')}</Text>}
    </Stack>
  );
}

export function EditConnectionPage() {
  const { t } = useTranslation();
  const id = Number(useParams().connectionId);
  const connection = useConnection(id);
  const engine = useEngine(connection.data?.db_type);

  if (connection.isError) return <PageError title={t('connections.unavailable')} error={connection.error} />;
  if (engine.isError) return <PageError title={t('connections.unavailable')} error={engine.error} />;
  if (!connection.data || !engine.data) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  if (!connection.data.editable) {
    return (
      <Stack>
        <PageTitle>{t('connections.editTitle', { name: connection.data.name })}</PageTitle>
        <Alert color="yellow" role="alert" title={t('common.noPermission')}>
          {t('connections.notEditable')}
        </Alert>
      </Stack>
    );
  }
  return (
    <Stack>
      <PageTitle>{t('connections.editTitle', { name: connection.data.name })}</PageTitle>
      <ConnectionForm engine={engine.data} connection={connection.data} />
    </Stack>
  );
}
