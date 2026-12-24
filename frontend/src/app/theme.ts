import { Alert, InputWrapper, createTheme } from '@mantine/core';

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
  defaultRadius: 'md',
  components: {
    // Sin esto, una tabla ancha dentro de un aviso lo ensancha y en móvil se cortan el texto y las páginas.
    // Y Mantine recorta lo que no cabe en el mensaje: los nombres largos (tablas, columnas, ficheros) se parten.
    Alert: Alert.extend({ styles: { body: { minWidth: 0 }, message: { overflowWrap: 'anywhere' } } }),
    InputWrapper: InputWrapper.extend({ defaultProps: { inputWrapperOrder: INPUT_WRAPPER_ORDER } }),
  },
});
