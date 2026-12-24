import { Table, type TableProps } from '@mantine/core';

/**
 * Tabla que se desplaza dentro de su contenedor si no cabe: las tarjetas y el panel recortan lo que sobresale, y en el
 * móvil se perdían columnas (WCAG 1.4.10). El área es enfocable y tiene nombre, para moverla con el teclado (2.1.1).
 */
export function ScrollTable({ label, ...props }: TableProps & { label: string }) {
  return (
    <Table.ScrollContainer
      minWidth={0}
      scrollAreaProps={{ viewportProps: { tabIndex: 0, role: 'region', 'aria-label': label } }}
    >
      <Table aria-label={label} {...props} />
    </Table.ScrollContainer>
  );
}
