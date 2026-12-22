import { expect, type Page, test } from './fixtures';

// Tokens de API personales (M4). Requiere el admin E2E (ver login.spec.ts) y el worker.
const ADMIN_USER = process.env.UBW_E2E_ADMIN_USER;
const ADMIN_PASSWORD = process.env.UBW_E2E_ADMIN_PASSWORD;

test.skip(!ADMIN_USER || !ADMIN_PASSWORD, 'Define UBW_E2E_ADMIN_USER y UBW_E2E_ADMIN_PASSWORD');

async function login(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Usuario').fill(ADMIN_USER ?? '');
  await page.getByLabel('Contraseña').fill(ADMIN_PASSWORD ?? '');
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.getByRole('button', { name: /Menú de usuario/ })).toBeVisible();
}

test('crear un token, lanzar con él sin sesión y revocarlo', async ({ page, playwright, baseURL }) => {
  test.setTimeout(120_000);
  const name = `e2e-token-${Date.now()}`;
  await login(page);
  await page.goto('/projects');
  await page.getByRole('button', { name: 'Nuevo proyecto' }).click();
  await page
    .getByRole('dialog')
    .getByRole('textbox', { name: /^Nombre/ })
    .fill(name);
  await page.getByRole('dialog').getByRole('button', { name: 'Crear proyecto' }).click();
  await expect(page.getByRole('heading', { name })).toBeVisible();
  const project = new URL(page.url()).pathname.split('/').pop() ?? '';

  await page.getByRole('link', { name: 'Tokens de API' }).click();
  await page.getByRole('button', { name: 'Nuevo token' }).click();
  await page.getByRole('dialog').getByRole('textbox', { name: 'Nombre' }).fill(name);
  await page.getByRole('dialog').getByRole('checkbox', { name: 'Lanzar ejecuciones' }).check();
  await page
    .getByRole('dialog')
    .getByLabel('Tu contraseña')
    .fill(ADMIN_PASSWORD ?? '');
  await page.getByRole('dialog').getByRole('button', { name: 'Crear token' }).click();
  const secret = (await page.getByRole('dialog').locator('pre').textContent()) ?? '';
  expect(secret).toMatch(/^ubw_pat_[\w-]{43}$/);
  await page.getByRole('button', { name: 'Ya lo he guardado' }).click();
  await expect(page.getByText(secret)).toHaveCount(0);

  const ci = await playwright.request.newContext({
    baseURL: baseURL ?? '',
    extraHTTPHeaders: { Authorization: `Bearer ${secret}` },
  });
  const launched = await ci.post(`/api/v1/projects/${project}/runs`, {
    data: { operation: 'noop', params: { steps: 1, step_seconds: 0 } },
  });
  expect(launched.status()).toBe(202);
  const { id } = (await launched.json()) as { id: string };
  await expect
    .poll(async () => ((await (await ci.get(`/api/v1/runs/${id}`)).json()) as { status: string }).status, {
      timeout: 60_000,
    })
    .toBe('succeeded');
  expect((await ci.get(`/api/v1/runs/${id}/archive`)).status()).toBe(200);
  expect((await ci.get('/api/v1/connections')).status()).toBe(403);
  expect((await ci.get('/api/v1/auth/me/tokens')).status()).toBe(403);
  expect((await ci.delete(`/api/v1/projects/${project}`)).status()).toBe(403);

  await page.getByRole('button', { name: `Revocar el token ${name}` }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Revocar' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect((await ci.get('/api/v1/runs')).status()).toBe(401);
  await ci.dispose();

  await page.goto(`/projects/${project}`);
  await page.getByRole('tab', { name: 'Ajustes' }).click();
  await page.getByRole('button', { name: 'Borrar proyecto' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Borrar' }).click();
  await expect(page.getByRole('heading', { name: 'Proyectos' })).toBeVisible();
});
