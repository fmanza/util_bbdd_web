import {
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Code,
  Group,
  List,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { PageTitle } from '../../components/PageTitle';
import { PageError } from '../../components/PageError';
import { Loading } from '../../components/Loading';
import { ScrollTable } from '../../components/ScrollTable';
import { DriverBadges } from './DriverBadges';
import { YesNo } from './EnginesPage';
import { type Engine, useEngine } from './useEngines';
import { PrepareDatabase } from './PrepareDatabase';

/** Operaciones de la matriz de util_bbdd (``get_engine_capabilities``, GAPS G5), en el orden de la ficha. */
const CAPABILITIES: { key: keyof Engine['capabilities']; label: string }[] = [
  { key: 'documentation', label: 'engines.capabilities.documentation' },
  { key: 'graphs', label: 'engines.capabilities.graphs' },
  { key: 'compare', label: 'engines.capabilities.compare' },
  { key: 'migrate_source', label: 'engines.migrateSource' },
  { key: 'migrate_target', label: 'engines.migrateTarget' },
  { key: 'dump', label: 'engines.capabilities.dump' },
  { key: 'dump_constraints', label: 'engines.capabilities.dumpConstraints' },
  { key: 'bulk', label: 'engines.capabilities.bulk' },
  { key: 'readiness', label: 'engines.readiness' },
  { key: 'async_supported', label: 'engines.async' },
];

/** Parámetro, tipo y valor por defecto completos, sin partir. */
const NOWRAP = { whiteSpace: 'nowrap' } as const;

export function EngineDetailPage() {
  const { t } = useTranslation();
  const { dbType } = useParams();
  const { data: engine, isPending, isError, error } = useEngine(dbType);

  if (isPending) {
    return (
      <Center>
        <Loading />
      </Center>
    );
  }
  if (isError) {
    return <PageError title={t('engines.unavailable')} error={error} />;
  }

  return (
    <Stack>
      {/* Ficha a 1000 px; la tabla de parámetros usa todo el ancho para no partir nombres ni valores. */}
      <Stack maw={1000}>
        <Group justify="space-between">
          <PageTitle>{engine.name}</PageTitle>
          <Button component={Link} to={`/connections/new?db_type=${engine.db_type}`}>
            {t('engines.newConnection')}
          </Button>
        </Group>
        <Text>{engine.description}</Text>
        <Card withBorder>
          <ScrollTable label={engine.name}>
            <Table.Tbody>
              <Table.Tr>
                <Table.Th>{t('engines.versions')}</Table.Th>
                <Table.Td>{engine.version_range || '—'}</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Th>{t('engines.port')}</Table.Th>
                <Table.Td>{engine.default_port ?? '—'}</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Th>{t('engines.drivers')}</Table.Th>
                <Table.Td>
                  <DriverBadges engine={engine} />
                </Table.Td>
              </Table.Tr>
              {engine.install_command && (
                <Table.Tr>
                  <Table.Th>{t('engines.install')}</Table.Th>
                  <Table.Td>
                    <Code>{engine.install_command}</Code>
                  </Table.Td>
                </Table.Tr>
              )}
              {engine.url_docs && (
                <Table.Tr>
                  <Table.Th>{t('engines.docs')}</Table.Th>
                  <Table.Td>
                    <Anchor href={engine.url_docs} target="_blank" rel="noopener noreferrer">
                      {engine.url_docs}
                    </Anchor>
                  </Table.Td>
                </Table.Tr>
              )}
            </Table.Tbody>
          </ScrollTable>
        </Card>
        <Stack gap="xs">
          <Title order={3}>{t('engines.operations')}</Title>
          <Table withTableBorder aria-label={t('engines.operations')}>
            <Table.Tbody>
              {CAPABILITIES.map(({ key, label }) => (
                <Table.Tr key={key}>
                  <Table.Th scope="row" w={260}>
                    {t(label)}
                  </Table.Th>
                  <Table.Td>
                    <YesNo value={engine.capabilities[key]} />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
        {engine.system_requirements.length > 0 && (
          <Stack gap="xs">
            <Title order={3}>{t('engines.requirements')}</Title>
            <List>
              {engine.system_requirements.map((requirement) => (
                <List.Item key={requirement}>{requirement}</List.Item>
              ))}
            </List>
          </Stack>
        )}
        <Stack gap="xs">
          <Title order={3}>{t('engines.features')}</Title>
          <Group gap={6}>
            {engine.features.map((feature) => (
              <Badge key={feature} variant="light" color="gray">
                {feature}
              </Badge>
            ))}
          </Group>
        </Stack>
      </Stack>
      <Stack gap="xs">
        <Title order={3}>{t('engines.params')}</Title>
        <Table.ScrollContainer minWidth={800}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th style={NOWRAP}>{t('engines.paramName')}</Table.Th>
                <Table.Th style={NOWRAP}>{t('engines.paramType')}</Table.Th>
                <Table.Th style={NOWRAP}>{t('engines.paramDefault')}</Table.Th>
                <Table.Th>{t('engines.paramDescription')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {engine.params.map((param) => (
                <Table.Tr key={param.name}>
                  <Table.Td style={NOWRAP}>
                    {/* Sin `preventGrowOverflow`: Group limita el ancho de cada hijo y recortaba las etiquetas. */}
                    <Group gap={4} wrap="nowrap" preventGrowOverflow={false}>
                      <Code style={{ flexShrink: 0 }}>{param.name}</Code>
                      {param.required && (
                        <Badge size="xs" color="red" variant="light" style={{ flexShrink: 0 }}>
                          {t('engines.required')}
                        </Badge>
                      )}
                      {param.kind !== 'plain' && (
                        <Badge size="xs" variant="outline" style={{ flexShrink: 0 }}>
                          {t(`engines.kinds.${param.kind}`)}
                        </Badge>
                      )}
                    </Group>
                  </Table.Td>
                  <Table.Td style={NOWRAP}>
                    {param.type}
                    {param.options && ` (${param.options.map((option) => option.value).join(', ')})`}
                  </Table.Td>
                  <Table.Td style={NOWRAP}>
                    {param.default === undefined || param.default === null ? '—' : String(param.default)}
                  </Table.Td>
                  <Table.Td>
                    <Text size="sm" fw={500}>
                      {param.label}
                    </Text>
                    {param.help && (
                      <Text size="sm" c="dimmed">
                        {param.help}
                      </Text>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      </Stack>
      {engine.capabilities.readiness && <PrepareDatabase dbType={engine.db_type} />}
    </Stack>
  );
}
