import { expect, type Page, test } from './fixtures';

// Listados con muchos elementos (ADR-016, regla 2): 60 tablas con el mismo prefijo, de muchas.sql y muchas_destino.sql.
// No es una spec: lo llama explorer.spec.ts con su sesión. Con los límites por defecto (el CI los sube), la suite roza
// los 30 inicios de sesión por minuto.

async function createConnection(page: Page, name: string, file: string): Promise<string> {
  await page.goto('/connections/new?db_type=sqlite');
  await page.getByRole('textbox', { name: /^Nombre/ }).fill(name);
  await page.getByRole('textbox', { name: /^Base de datos/ }).fill(file);
  const readOnly = page.getByRole('switch', { name: /^Solo lectura/ });
  if (!(await readOnly.isChecked())) await readOnly.click({ force: true });
  await page.getByRole('button', { name: 'Crear conexión' }).click();
  await expect(page.getByRole('heading', { name })).toBeVisible();
  return page.url();
}

async function associate(page: Page, connection: string, alias: string) {
  await page.getByRole('tab', { name: 'Conexiones' }).click();
  await page.getByRole('combobox', { name: 'Conexión' }).selectOption({ label: `${connection} (sqlite)` });
  await page.getByRole('textbox', { name: /^Alias/ }).fill(alias);
  await page.getByRole('button', { name: 'Asociar' }).click();
  await expect(page.getByRole('cell', { name: alias, exact: true })).toBeVisible();
}

/** Busca una tabla en el explorador y llega al último aviso de la vista previa del volcado. */
export async function checkBigLists(page: Page) {
  const stamp = `${Date.now()}-${test.info().repeatEachIndex}`;
  const [src, dst, project] = [`e2e-list-src-${stamp}`, `e2e-list-dst-${stamp}`, `e2e-list-${stamp}`];
  const dstUrl = await createConnection(page, dst, 'e2e-muchas-destino.db');
  const srcUrl = await createConnection(page, src, 'e2e-muchas.db');

  // Explorador: letra, páginas, teclado y búsqueda.
  await page.getByRole('link', { name: 'Explorar' }).click();
  const tables = page.getByRole('list', { name: 'Tablas' });
  await expect(tables.getByRole('listitem')).toHaveCount(30, { timeout: 30_000 });
  await expect(page.getByRole('button', { name: 'M', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'Página siguiente de la lista' }).press('Enter');
  await expect(tables.getByRole('button', { name: 'mvg_tabla_060' })).toBeVisible();
  await page.getByRole('textbox', { name: 'Filtrar objetos' }).fill('tabla_042');
  await expect(tables.getByRole('listitem')).toHaveCount(1);
  await tables.getByRole('button', { name: 'mvg_tabla_042' }).press('Enter');
  await expect(page.getByRole('tab', { name: 'Columnas (2)' })).toBeVisible({ timeout: 30_000 });
  // Sin la búsqueda, la lista queda en la página de la tabla elegida.
  await page.getByRole('textbox', { name: 'Filtrar objetos' }).fill('');
  await expect(tables.getByRole('button', { name: 'mvg_tabla_042' })).toHaveAttribute('aria-current', 'true');

  // Vista previa del volcado: un aviso por tabla, y se llega al último.
  await page.goto('/projects');
  await page.getByRole('button', { name: 'Nuevo proyecto' }).click();
  const create = page.getByRole('dialog');
  await create.getByRole('textbox', { name: /^Nombre/ }).fill(project);
  await create.getByRole('button', { name: 'Crear proyecto' }).click();
  await expect(page.getByRole('heading', { name: project })).toBeVisible();
  const projectUrl = page.url();
  await associate(page, src, 'origen');
  await associate(page, dst, 'destino');
  await page.getByRole('tab', { name: 'Ejecuciones', exact: true }).click();
  await page.getByRole('button', { name: 'Lanzar ejecución' }).click();
  const launch = page.getByRole('dialog');
  await launch.getByRole('radio', { name: 'Volcado de datos: vista previa', exact: true }).click();
  await launch.getByRole('combobox', { name: 'Conexión origen' }).selectOption('origen');
  await launch.getByRole('combobox', { name: 'Conexión destino' }).selectOption('destino');
  await launch.getByRole('button', { name: 'Lanzar' }).click();
  await expect(page).toHaveURL(/\/runs\//);
  const warnings = page.getByRole('table', { name: 'Tipos y datos' });
  await expect(warnings).toBeVisible({ timeout: 120_000 });
  await expect(warnings.getByRole('cell', { name: 'mvg_tabla_060' })).toHaveCount(0);
  // En móvil, la tabla se desplaza dentro del aviso y las páginas no quedan cortadas.
  await page.setViewportSize({ width: 375, height: 812 });
  const alert = page.getByRole('alert').filter({ hasText: 'Tipos y datos' });
  await expect.poll(() => alert.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole('textbox', { name: 'Buscar aviso' }).fill('tabla_060');
  await expect(warnings.getByRole('cell', { name: 'mvg_tabla_060' })).toBeVisible();
  await expect(warnings.getByText('Puede no caber')).toBeVisible();
  const download = page.waitForEvent('download');
  await alert.getByRole('button', { name: /^CSV de todo/ }).click();
  expect((await download).suggestedFilename()).toMatch(/^volcado_avisos_.*\.csv$/);

  // Limpieza.
  await page.goto(projectUrl);
  await page.getByRole('tab', { name: 'Ajustes' }).click();
  await page.getByRole('button', { name: 'Borrar proyecto' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Borrar' }).click();
  for (const url of [srcUrl, dstUrl]) {
    await page.goto(url);
    await page.getByRole('button', { name: 'Borrar' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Borrar' }).click();
    await expect(page.getByRole('heading', { name: 'Conexiones' })).toBeVisible();
  }
}
