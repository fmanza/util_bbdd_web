import { Modal as MantineModal, type ModalProps } from '@mantine/core';
import { useEffect, useRef } from 'react';

import { restoreFocus } from './focus';

/** Mantine devuelve el foco 10 ms después de cerrar; esto va detrás. */
const AFTER_MANTINE_MS = 20;

/**
 * Diálogo de la aplicación: el `Modal` de Mantine, que al cerrarse devuelve siempre el foco a quien lo abrió (WCAG
 * 2.4.3). Mantine solo lo hace si el diálogo sigue montado con `opened={false}`, no con `{estado && <Modal opened>}`.
 * Si quien lo abrió desaparece (la fila borrada), el foco va al encabezado de su zona.
 */
export function Modal(props: ModalProps) {
  const { opened } = props;
  const opener = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!opened) return undefined;
    // La trampa de foco lo mueve con un temporizador: aquí sigue en quien abrió el diálogo.
    const active = document.activeElement;
    if (active instanceof HTMLElement && active !== document.body) opener.current = active;
    return () => {
      const element = opener.current;
      if (element) window.setTimeout(() => restoreFocus(element), AFTER_MANTINE_MS);
    };
  }, [opened]);
  return <MantineModal {...props} />;
}
