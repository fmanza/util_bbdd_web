import '@testing-library/jest-dom/vitest';
import i18n, { LANGUAGE_STORAGE_KEY } from '../i18n';
import enFeatures from '../i18n/en/features.json';
import features from '../i18n/es/features.json';

import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// En la app las traducciones de las pantallas llegan con la primera ruta lazy; en los tests, desde el principio.
i18n.addResourceBundle('es', 'translation', features, true, true);
i18n.addResourceBundle('en', 'translation', enFeatures, true, true);
// Los tests buscan textos en español: el idioma se fija aunque jsdom diga `en-US` en `navigator.languages`.
await i18n.changeLanguage('es');
document.documentElement.lang = 'es';

// jsdom no implementa matchMedia ni ResizeObserver, que Mantine usa.
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
window.ResizeObserver = ResizeObserverStub;

// Combobox de Mantine (Select) desplaza la opción activa; jsdom no implementa scrollIntoView.
Element.prototype.scrollIntoView = vi.fn();

// Textarea con autosize de Mantine escucha la carga de fuentes; jsdom no implementa document.fonts.
Object.defineProperty(document, 'fonts', {
  configurable: true,
  value: { addEventListener: vi.fn(), removeEventListener: vi.fn(), ready: Promise.resolve() },
});

// Con toda la suite en paralelo (Mantine + lazy routes), 1 s de espera por defecto se queda corto; 3 s, también
// con 32 procesos. Por debajo de `testTimeout` (vite.config.ts), para que el error diga qué no apareció.
configure({ asyncUtilTimeout: 10_000 });

afterEach(() => {
  cleanup();
  // Tema (1.21.0): Mantine lo guarda en localStorage y en <html>; cada test empieza en `auto`.
  localStorage.removeItem('ubw-color-scheme');
  document.documentElement.removeAttribute('data-mantine-color-scheme');
  // Idioma: cada test empieza en español.
  localStorage.removeItem(LANGUAGE_STORAGE_KEY);
  if (i18n.language !== 'es') void i18n.changeLanguage('es');
  document.documentElement.lang = 'es';
  vi.unstubAllGlobals();
});
