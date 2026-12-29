import {
  Alert,
  Drawer,
  FileInput,
  InputWrapper,
  Modal,
  UnstyledButton,
  createTheme,
  mergeThemeOverrides,
} from '@mantine/core';
import type { TFunction } from 'i18next';

import { StableButton } from '../components/StableButton';

/**
 * Regla de formularios del proyecto: la ayuda (`description`) va debajo del campo, para que en filas de varias
 * columnas todos los campos empiecen a la misma altura, tengan ayuda o no (`frontend.instructions.md`).
 */
export const INPUT_WRAPPER_ORDER: ('label' | 'input' | 'description' | 'error')[] = [
  'label',
  'input',
  'description',
  'error',
];

export const theme = createTheme({
  primaryColor: 'blue',
  // Blanco sobre el tono 6 de Mantine se queda en 3,55:1; el resto de colores, en `palette.ts`.
  primaryShade: { light: 8, dark: 8 },
  defaultRadius: 'md',
  components: {
    // Sin esto, una tabla ancha dentro de un aviso lo ensancha y en móvil se cortan el texto y las páginas.
    // Y Mantine recorta lo que no cabe en el mensaje: los nombres largos (tablas, columnas, ficheros) se parten.
    Alert: Alert.extend({ styles: { body: { minWidth: 0 }, message: { overflowWrap: 'anywhere' } } }),
    InputWrapper: InputWrapper.extend({ defaultProps: { inputWrapperOrder: INPUT_WRAPPER_ORDER } }),
    // Base de `Button`, `ActionIcon`, páginas…: al desactivarse no pierden el foco.
    UnstyledButton: UnstyledButton.extend({ defaultProps: { component: StableButton } }),
  },
});

/** Tema con los textos que Mantine deja sin nombre accesible (cerrar, quitar), en el idioma activo. */
export function localizedTheme(t: TFunction) {
  const close = { 'aria-label': t('common.close') };
  return mergeThemeOverrides(theme, {
    components: {
      Modal: Modal.extend({ defaultProps: { closeButtonProps: close } }),
      Drawer: Drawer.extend({ defaultProps: { closeButtonProps: close } }),
      Alert: Alert.extend({ defaultProps: { closeButtonLabel: t('common.closeNotice') } }),
      FileInput: FileInput.extend({
        defaultProps: { clearButtonProps: { 'aria-label': t('common.clearFile') } },
      }),
    },
  });
}
