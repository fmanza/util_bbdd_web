import { readFile } from 'node:fs/promises';

import { expect, type Page, test as base } from '@playwright/test';

export { expect, type Locator, type Page } from '@playwright/test';

/**
 * `test` con vigilancia de la CSP de la SPA (Fase 10): falla si la página registra una violación de **su** CSP.
 * Los iframes de vistas previas y del sitio HTML tienen una CSP propia más estricta (`default-src 'none'`, ADR-007)
 * y pueden registrar bloqueos esperados del contenido generado (Chromium los atribuye a veces a la página
 * principal): se reconocen por esa directiva o por su URL (`/api/v1/runs/…`). Los bloqueos de iframes
 * (`Framing …`: `frame-src`, `frame-ancestors`) nunca se esperan: dejan el sitio sin panel de detalle.
 */
export const test = base.extend({
  page: async ({ page }, provide) => {
    const violations: string[] = [];
    page.on('console', (message) => {
      const text = message.text();
      const source = message.location().url;
      const sandboxed = source.includes('/api/v1/runs/') || text.includes(`"default-src 'none'"`);
      const framing = text.startsWith('Framing ');
      if (text.includes('Content Security Policy') && (framing || !sandboxed)) {
        violations.push(`${text} (${source})`);
      }
    });
    await provide(page);
    expect(violations, 'Violaciones de la CSP de la SPA').toEqual([]);
  },
});

/** Descarga el libro Excel de la cabecera de un resultado (3.17.0) y comprueba su nombre y que es un `.xlsx` (ZIP). */
export async function expectExcel(page: Page, label: string, file: string) {
  const link = page.getByRole('link', { name: `Descargar ${file}`, exact: true });
  await expect(link).toContainText(label);
  const [download] = await Promise.all([page.waitForEvent('download'), link.click()]);
  expect(download.suggestedFilename()).toContain(file);
  const content = await readFile(await download.path());
  expect(content.subarray(0, 2).toString()).toBe('PK');
}
