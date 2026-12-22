import { expect, type Page, test } from './fixtures';

// Ejecuciones programadas (M3). Requiere el admin E2E (ver login.spec.ts) y el worker, que es quien las lanza.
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

// La zona del navegador se fija: en UTC (el runner del CI) el campo ya vale «UTC» y escribir lo mismo no filtra la lista.
test.use({ timezoneId: 'Europe/Madrid' });

/** `HH:MM` en UTC de dentro de uno o dos minutos: siempre quedan al menos 15 s para guardar. */
function soon(): string {
  return new Date(Date.now() + 75_000).toISOString().slice(11, 16);
}

test('guardar una ejecución, programarla y que el worker la lance a su hora', async ({ page }) => {
  test.setTimeout(180_000);
  const name = `e2e-programada-${Date.now()}`;
  await login(page);
  await page.goto('/projects');
  await page.getByRole('button', { name: 'Nuevo proyecto' }).click();
  await page
    .getByRole('dialog')
    .getByRole('textbox', { name: /^Nombre/ })
    .fill(name);
  await page.getByRole('dialog').getByRole('button', { name: 'Crear proyecto' }).click();
  await expect(page.getByRole('heading', { name })).toBeVisible();

  await page.getByRole('button', { name: 'Lanzar ejecución' }).click();
  await page.getByRole('dialog').getByRole('radio', { name: 'Prueba del motor de ejecuciones' }).click();
  await page.getByRole('dialog').getByRole('textbox', { name: 'Pasos' }).fill('1');
  await page.getByRole('dialog').getByRole('textbox', { name: 'Segundos por paso' }).fill('0');
  await page.getByRole('dialog').getByRole('button', { name: 'Lanzar' }).click();
  await expect(page.getByText('Correcta')).toBeVisible({ timeout: 60_000 });
  await page.getByRole('button', { name: 'Guardar ejecución' }).click();
  await page.getByRole('dialog').getByRole('textbox', { name: 'Nombre' }).fill('Nocturna');
  await page.getByRole('dialog').getByRole('button', { name: 'Guardar' }).click();
  await page.getByRole('link', { name: 'Ver las ejecuciones guardadas' }).click();

  await expect(page.getByText('Sin programar')).toBeVisible();
  await page.getByRole('button', { name: 'Programar Nocturna' }).click();
  const dialog = page.getByRole('dialog', { name: 'Programar «Nocturna»' });
  await dialog.getByRole('combobox', { name: 'Zona horaria' }).fill('UTC');
  await page.getByRole('option', { name: 'UTC', exact: true }).click();
  const time = soon();
  await dialog.getByLabel('Hora', { exact: true }).fill(time);
  await dialog.getByRole('button', { name: 'Guardar' }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText(`Cada día a las ${time} (UTC)`)).toBeVisible();

  const last = page.getByRole('link', { name: /^Última:/ });
  await expect(async () => {
    await page.reload();
    await expect(last).toBeVisible({ timeout: 3_000 });
  }).toPass({ timeout: 110_000, intervals: [5_000] });
  await last.click();
  await expect(page.getByText('Lanzada por la programación')).toBeVisible();
  await expect(page.getByText('Correcta')).toBeVisible({ timeout: 60_000 });

  await page.getByRole('link', { name }).click();
  await page.getByRole('tab', { name: 'Ajustes' }).click();
  await page.getByRole('button', { name: 'Borrar proyecto' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Borrar' }).click();
  await expect(page.getByRole('heading', { name: 'Proyectos' })).toBeVisible();
});
