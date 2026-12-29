// Dónde queda el foco del teclado cuando desaparece el elemento que lo tenía (WCAG 2.4.3).

const lost = () => document.activeElement === null || document.activeElement === document.body;

/** Lleva el foco al encabezado de `area` o, si `area` ya no está en la página, al de la página actual. */
function focusHeading(area: Element | null) {
  const main = document.querySelector('main');
  const root = area?.isConnected ? area : main;
  const target =
    root?.querySelector<HTMLElement>('h2, h3, h4') ?? main?.querySelector<HTMLElement>('h2') ?? main;
  if (!target) return;
  if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1');
  target.focus();
}

/**
 * Si `element` (por defecto, el que tiene el foco) desaparece con el foco puesto —la fila borrada, el botón «Cancelar»
 * de lo que ya terminó—, lo recoge `fallback` o, si no hay, el encabezado de su zona: el panel de la pestaña o la
 * página. Deja de vigilar en cuanto el foco va a otro sitio.
 */
export function guardFocus(element = document.activeElement, fallback?: HTMLElement | null): void {
  if (!(element instanceof HTMLElement) || element === document.body) return;
  const area = element.closest('[role="tabpanel"], main');
  const stop = () => {
    observer.disconnect();
    document.removeEventListener('focusin', onFocusIn);
    element.removeEventListener('focusout', onFocusOut);
  };
  const check = () => {
    if (element.isConnected) return;
    stop();
    if (!lost()) return;
    if (fallback?.isConnected) fallback.focus();
    else focusHeading(area);
  };
  const onFocusIn = (event: FocusEvent) => {
    if (event.target !== element) stop();
  };
  // Un clic en una zona sin foco también lo quita; al borrar el elemento, algunos navegadores lanzan `focusout`.
  const onFocusOut = () => window.setTimeout(() => element.isConnected && stop(), 0);
  const observer = new MutationObserver(check);
  observer.observe(document.body, { childList: true, subtree: true });
  document.addEventListener('focusin', onFocusIn);
  element.addEventListener('focusout', onFocusOut);
  check();
}

/** Devuelve el foco a `element` (quien abrió un diálogo), si no ha ido ya a otro sitio, y lo vigila. */
export function restoreFocus(element: HTMLElement): void {
  if (!lost() && document.activeElement !== element) return;
  if (element.isConnected) element.focus({ preventScroll: true });
  guardFocus(element);
}

/** Lleva el foco al primer campo con error de `form` cuando React haya pintado los errores (WCAG 3.3.1 y 4.1.3). */
export function focusFirstInvalid(form: HTMLFormElement): void {
  window.setTimeout(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
}
