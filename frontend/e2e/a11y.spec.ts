/// <reference lib="dom" />
import AxeBuilder from '@axe-core/playwright';

import { expect, type Locator, type Page, test } from './fixtures';

// Accesibilidad (WCAG 2.2 AA) en un navegador de verdad: axe sobre las pantallas principales en los dos temas, y lo que
// axe no ve (dónde queda el foco, si se ve y si lo tapa la cabecera). Requiere el admin E2E (ver login.spec.ts), el
// worker y, para la comparación, las BD SQLite de scripts/e2e_prepare.sh.
const ADMIN_USER = process.env.UBW_E2E_ADMIN_USER;
const ADMIN_PASSWORD = process.env.UBW_E2E_ADMIN_PASSWORD;

test.skip(!ADMIN_USER || !ADMIN_PASSWORD, 'Define UBW_E2E_ADMIN_USER y UBW_E2E_ADMIN_PASSWORD');

const WCAG = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];

async function login(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Usuario').fill(ADMIN_USER ?? '');
  await page.getByLabel('Contraseña').fill(ADMIN_PASSWORD ?? '');
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.getByRole('button', { name: /Menú de usuario/ })).toBeVisible();
}

/** Llamada a la API con la sesión de la página. */
async function api<T>(page: Page, method: string, path: string, data?: unknown): Promise<T> {
  const cookies = await page.context().cookies();
  const csrf = cookies.find((cookie) => cookie.name.endsWith('ubw_csrf'))?.value ?? '';
  const response = await page.request.fetch(`/api/v1${path}`, {
    method,
    headers: { 'X-CSRF-Token': csrf },
    ...(data === undefined ? {} : { data }),
  });
  expect(response.ok(), `${method} ${path}: ${response.status()}`).toBe(true);
  return (response.status() === 204 ? undefined : await response.json()) as T;
}

async function createProject(page: Page, name: string): Promise<number> {
  return (await api<{ id: number }>(page, 'POST', '/projects', { name })).id;
}

/** Lanza una ejecución y espera a que termine; devuelve su ruta en la aplicación. */
async function launch(page: Page, project: number, operation: string, params: object): Promise<string> {
  const { id } = await api<{ id: string }>(page, 'POST', `/projects/${project}/runs`, { operation, params });
  await expect
    .poll(async () => (await api<{ status: string }>(page, 'GET', `/runs/${id}`)).status, { timeout: 90_000 })
    .toBe('succeeded');
  return `/runs/${id}`;
}

/** Sin incumplimientos de WCAG 2.2 AA según axe en la pantalla actual. */
async function audit(page: Page, screen: string) {
  // Los colores a medio aparecer de una transición no son los que se leen.
  await page.addStyleTag({ content: '*{transition:none!important;animation:none!important}' });
  await expect(page.getByRole('status').filter({ hasText: 'Cargando…' })).toHaveCount(0, { timeout: 30_000 });
  const { violations } = await new AxeBuilder({ page })
    .withTags(WCAG)
    // Informe HTML de la comparación: lo genera util_bbdd, con sus colores; no se corrige desde esta aplicación.
    .exclude('iframe[title="Informe HTML de la comparación"]')
    // Chromium da el foco a una zona con desplazamiento sin controles; axe pide un `tabindex` que aquí no hace falta.
    .disableRules(['scrollable-region-focusable'])
    .analyze();
  const found = violations.flatMap(({ id, nodes }) =>
    nodes
      // Enlaces de ejecución: el nombre lleva el identificador completo, que contiene el corto que se ve.
      .filter(
        ({ html }) =>
          id !== 'label-content-name-mismatch' || !html.includes('aria-label="Abrir la ejecución '),
      )
      .map((node) => `${id}: ${node.html.slice(0, 160)} ${node.failureSummary ?? ''}`),
  );
  expect(found, `Incumplimientos en ${screen}`).toEqual([]);
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`axe, tema ${colorScheme}`, () => {
    test.use({ colorScheme });

    test('login, inicio, listas, formularios y administración', async ({ page }) => {
      test.setTimeout(240_000);
      await page.goto('/login');
      await expect(page.locator('html')).toHaveAttribute('data-mantine-color-scheme', colorScheme);
      await page.getByRole('button', { name: 'Iniciar sesión' }).click();
      await audit(page, 'login con errores');
      await login(page);
      await expect(page.getByText('Servicio operativo')).toBeVisible();
      await audit(page, 'inicio');

      for (const [path, heading] of [
        ['/projects', 'Proyectos'],
        ['/connections', 'Conexiones'],
        ['/engines/postgresql', /PostgreSQL/],
        ['/account/storage', 'Mi espacio'],
        ['/account/tokens', 'Tokens de API'],
        ['/admin/users', 'Usuarios'],
        ['/admin/roles', 'Roles'],
        ['/admin/run-limits', /Límites/],
        ['/admin/audit', 'Auditoría'],
        ['/help', /./],
      ] as const) {
        await page.goto(path);
        await expect(page.getByRole('main').getByRole('heading', { name: heading }).first()).toBeVisible();
        await audit(page, path);
      }

      await page.goto('/connections/new?db_type=postgresql');
      await page.getByRole('button', { name: 'Crear conexión' }).click();
      await expect(page.locator('[aria-invalid="true"]').first()).toBeFocused();
      await audit(page, 'conexión nueva con errores');

      await page.goto('/projects');
      await page.getByRole('button', { name: 'Nuevo proyecto' }).click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await audit(page, 'diálogo de proyecto');
      await page.keyboard.press('Escape');
      await page.keyboard.press('F1');
      await expect(page.getByRole('dialog', { name: 'Ayuda' }).getByRole('heading').first()).toBeVisible();
      await audit(page, 'panel de ayuda');
    });

    test('formulario de lanzamiento y resultados', async ({ page }) => {
      test.skip(!process.env.UBW_E2E_SQLITE, 'Define UBW_E2E_SQLITE');
      test.setTimeout(240_000);
      const stamp = `${colorScheme}-${Date.now()}`;
      await login(page);
      const project = await createProject(page, `e2e-axe-${stamp}`);
      const connections: number[] = [];
      for (const [alias, file] of [
        ['v1', 'e2e-tienda.db'],
        ['v2', 'e2e-tienda-v2.db'],
      ]) {
        const { id } = await api<{ id: number }>(page, 'POST', '/connections', {
          name: `e2e-axe-${alias}-${stamp}`,
          db_type: 'sqlite',
          params: { database: file },
          read_only: true,
          visibility: 'private',
        });
        connections.push(id);
        await api(page, 'POST', `/projects/${project}/connections`, { connection_id: id, alias });
      }

      const compare = await launch(page, project, 'compare', {
        source_connection: 'v1',
        target_connection: 'v2',
      });
      await page.goto(compare);
      const tile = page.getByRole('main').locator('button[aria-pressed]').first();
      // El primer diff tras arrancar el servidor puede tardar más de los 5 s por defecto.
      await expect(tile).toBeVisible({ timeout: 30_000 });
      await audit(page, 'comparación');

      // El contador se enfoca con el teclado y su contorno se ve.
      await tile.focus();
      await page.keyboard.press('Shift+Tab');
      await page.keyboard.press('Tab');
      await expect(tile).toBeFocused();
      expect(
        await tile.evaluate((el) => {
          const style = getComputedStyle(el);
          return style.outlineStyle === 'none' ? 0 : parseFloat(style.outlineWidth);
        }),
      ).toBeGreaterThanOrEqual(2);
      await page.keyboard.press('Space');
      await expect(tile).toHaveAttribute('aria-pressed', 'true');
      await audit(page, 'comparación filtrada');

      const doc = await launch(page, project, 'documentation', {
        connection: 'v1',
        word: true,
        excel: true,
        markdown: true,
      });
      await page.goto(doc);
      await page.getByRole('button', { name: 'Markdown', exact: true }).click();
      await expect(page.getByTitle(/^Página Markdown/)).toBeVisible();
      await audit(page, 'documentación');

      await page.goto(`/projects/${project}`);
      await page.getByRole('button', { name: 'Lanzar ejecución' }).click();
      await expect(page.getByRole('dialog').getByRole('radio').first()).toBeVisible();
      await audit(page, 'formulario de lanzamiento');

      await api(page, 'DELETE', `/projects/${project}`);
      for (const id of connections) await api(page, 'DELETE', `/connections/${id}`);
    });
  });
}

/** Abre un diálogo con Intro desde `opener`, comprueba que el foco entra, lo cierra con Esc y que el foco vuelve. */
async function openAndClose(page: Page, opener: Locator, dialogName: string | RegExp) {
  await opener.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: dialogName });
  await expect(dialog).toBeVisible();
  await expect.poll(() => dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
}

test('los diálogos se abren y se cierran con el teclado, y el foco vuelve a su sitio', async ({ page }) => {
  test.setTimeout(120_000);
  const stamp = Date.now();
  await login(page);
  const project = await createProject(page, `e2e-foco-${stamp}`);
  const run = await launch(page, project, 'noop', { steps: 1, step_seconds: 0 });

  await page.goto('/projects');
  await openAndClose(page, page.getByRole('button', { name: 'Nuevo proyecto' }), 'Nuevo proyecto');
  await page.goto('/admin/users');
  await openAndClose(page, page.getByRole('button', { name: 'Nuevo usuario' }), 'Nuevo usuario');
  await page.goto('/admin/roles');
  await openAndClose(page, page.getByRole('button', { name: 'Ver el rol Usuario' }), /Usuario/);
  await page.goto('/account/tokens');
  await openAndClose(page, page.getByRole('button', { name: 'Nuevo token' }), 'Nuevo token');
  await page.goto(run);
  await openAndClose(page, page.getByRole('button', { name: /^Purgar/ }), /./);
  await page.goto(`/projects/${project}`);
  await openAndClose(page, page.getByRole('button', { name: 'Lanzar ejecución' }), /./);

  // Al confirmar el borrado, el botón que abrió el diálogo desaparece: el foco no se queda en `<body>`.
  await page.goto(`/projects/${project}?tab=settings`);
  await page.getByRole('button', { name: 'Borrar proyecto' }).press('Enter');
  const confirm = page.getByRole('dialog').getByRole('button', { name: 'Borrar' });
  await confirm.focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/projects$/);
  await expect
    .poll(() => page.evaluate(() => document.activeElement?.tagName ?? 'BODY'), { timeout: 10_000 })
    .not.toBe('BODY');
});

test('login erróneo: se anuncia y el foco va al campo que hay que corregir', async ({ page }) => {
  await page.goto('/login');
  const [username, password] = [page.getByLabel('Usuario'), page.getByLabel('Contraseña')];
  await page.getByRole('button', { name: 'Iniciar sesión' }).press('Enter');
  await expect(username).toBeFocused();
  await expect(username).toHaveAccessibleDescription('Campo obligatorio');

  await username.fill('no-existe');
  await password.fill('no-es-la-contrasena');
  await password.press('Enter');
  await expect(page.getByRole('alert')).toContainText('Credenciales no válidas');
  await expect(password).toBeFocused();
  await expect(password).toHaveValue('');
});

test('retrocediendo con Mayús+Tab, la cabecera fija no tapa el elemento enfocado', async ({ page }) => {
  await login(page);
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto('/admin/run-limits');
  const fields = page.getByRole('main').locator('input:enabled');
  await expect(fields.nth(5)).toBeVisible();
  await fields.last().focus();
  const hidden: string[] = [];
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press('Shift+Tab');
    const covered = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || !el.closest('main')) return null;
      const { x, y, width, height } = el.getBoundingClientRect();
      const top = document.elementFromPoint(x + width / 2, y + height / 2);
      return top?.closest('header') ? (el.getAttribute('aria-label') ?? el.id) : null;
    });
    if (covered) hidden.push(covered);
  }
  expect(hidden).toEqual([]);
});
