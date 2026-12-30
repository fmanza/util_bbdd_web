import { Badge, Center, Code, List, Stack, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';

import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { PageTitle } from '../../components/PageTitle';
import { ScrollTable } from '../../components/ScrollTable';
import { type ImageVariant, useServerImage } from './useServerImage';

const COLORS: Record<ImageVariant['status'], string> = {
  ready: 'green',
  incomplete: 'orange',
  absent: 'gray',
};

/** Administración › Imagen del servidor (permiso `runs.admin`): qué motores opcionales admite la imagen instalada. */
export function ServerImagePage() {
  const { t } = useTranslation();
  const image = useServerImage();
  return (
    <Stack maw={1100}>
      <PageTitle>{t('serverImage.title')}</PageTitle>
      <Text size="sm" c="dimmed">
        {t('serverImage.intro')}
      </Text>
      {image.isPending && (
        <Center>
          <Loading />
        </Center>
      )}
      {image.isError && <ErrorAlert error={image.error} />}
      {image.data && (
        <ScrollTable label={t('serverImage.title')}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('serverImage.variant')}</Table.Th>
              <Table.Th>{t('serverImage.status')}</Table.Th>
              <Table.Th>{t('serverImage.pieces')}</Table.Th>
              <Table.Th>{t('serverImage.buildArg')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {image.data.variants.map((variant) => (
              <Table.Tr key={variant.name}>
                <Table.Th scope="row">{t(`serverImage.variants.${variant.name}`)}</Table.Th>
                <Table.Td>
                  <Badge color={COLORS[variant.status]} variant="light">
                    {t(`serverImage.statuses.${variant.status}`)}
                  </Badge>
                </Table.Td>
                <Table.Td>
                  <List size="sm" listStyleType="none">
                    {variant.checks.map((check) => (
                      <List.Item key={check.name}>
                        {t(check.ok ? 'serverImage.present' : 'serverImage.missing', {
                          piece: t(`serverImage.checks.${check.name}`),
                        })}
                      </List.Item>
                    ))}
                  </List>
                </Table.Td>
                <Table.Td>
                  <Code>{`${variant.build_arg}=true`}</Code>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </ScrollTable>
      )}
    </Stack>
  );
}
