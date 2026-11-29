import { Card, SimpleGrid, Text } from '@mantine/core';

export interface StatTile {
  /** Clave estable (React). */
  key: string;
  label: string;
  value: number | string;
  /** Color del valor (p. ej. `red` si hay errores). */
  color?: string | undefined;
}

/** Una cifra del resumen (tarjeta con etiqueta y valor). */
export function Stat({ label, value, color }: Omit<StatTile, 'key'>) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text fw={700} size="xl" {...(color ? { c: color } : {})}>
        {value}
      </Text>
    </Card>
  );
}

/** Contadores del resumen de un resultado (ADR-016): una tarjeta por cifra, en rejilla. */
export function StatTiles({ tiles, cols = 4 }: { tiles: StatTile[]; cols?: number }) {
  return (
    <SimpleGrid cols={{ base: 2, sm: cols }}>
      {tiles.map(({ key, ...tile }) => (
        <Stat key={key} {...tile} />
      ))}
    </SimpleGrid>
  );
}
