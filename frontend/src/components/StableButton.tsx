import { type ComponentPropsWithRef, type FocusEvent, type MouseEvent, useState } from 'react';

/**
 * `<button>` que no pierde el foco al desactivarse (WCAG 2.4.3): el navegador lleva a `<body>` el foco de un botón que
 * pasa a `disabled`, y con teclado se vuelve a empezar la página. Mientras tiene el foco se queda en `aria-disabled` e
 * ignora el clic; al salir de él pasa a `disabled`. Lo aplica el tema a todos los botones de Mantine (`app/theme.ts`),
 * que se desactivan solos con `loading`.
 */
export function StableButton({
  disabled = false,
  type = 'button',
  onClick,
  onFocus,
  onBlur,
  ...props
}: ComponentPropsWithRef<'button'>) {
  const [focused, setFocused] = useState(false);
  const held = disabled && focused;
  return (
    <button
      {...props}
      type={type}
      disabled={disabled && !held}
      aria-disabled={held || props['aria-disabled']}
      onFocus={(event: FocusEvent<HTMLButtonElement>) => {
        setFocused(true);
        onFocus?.(event);
      }}
      onBlur={(event: FocusEvent<HTMLButtonElement>) => {
        setFocused(false);
        onBlur?.(event);
      }}
      onClick={(event: MouseEvent<HTMLButtonElement>) => {
        if (held) {
          // También evita el envío del formulario.
          event.preventDefault();
          event.stopPropagation();
          return;
        }
        onClick?.(event);
      }}
    />
  );
}
