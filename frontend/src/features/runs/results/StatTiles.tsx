import { Card, SimpleGrid, Text } from '@mantine/core';

export interface StatTile {
  /** Clave estable (React). */
  key: string;
  label: string;
  value: number | string;
  /** Color del valor (p. ej. `red` si hay errores). */
  color?: string | undefined;
  /** El contador filtra la lista de debajo (ADR-016, regla 2): se pinta como botón con `aria-pressed`. */
  onClick?: (() => void) | undefined;
  /** Filtro aplicado. */
  active?: boolean | undefined;
}

/** Una cifra del resumen (tarjeta con etiqueta y valor); con `onClick`, un botón que filtra. */
export function Stat({ label, value, color, onClick, active }: Omit<StatTile, 'key'>) {
  const body = (
    <>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text fw={700} size="xl" {...(color ? { c: color } : {})}>
        {value}
      </Text>
    </>
  );
  if (!onClick) {
    return (
      <Card withBorder padding="sm">
        {body}
      </Card>
    );
  }
  return (
    <Card
      withBorder
      padding="sm"
      component="button"
      type="button"
      // `Paper` quita el contorno de foco (`outline: 0`); esta clase de Mantine lo devuelve (WCAG 2.4.7).
      className="mantine-focus-auto"
      onClick={onClick}
      aria-pressed={active === true}
      style={{
        textAlign: 'start',
        cursor: 'pointer',
        font: 'inherit',
        color: 'inherit',
        borderColor: active ? 'var(--mantine-primary-color-filled)' : undefined,
        background: active ? 'var(--mantine-primary-color-light)' : undefined,
      }}
    >
      {body}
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
