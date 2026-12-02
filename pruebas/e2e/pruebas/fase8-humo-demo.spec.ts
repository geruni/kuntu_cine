// Fase 8, T-055: prueba de humo contra `demo` (E11 §5.3 paso 4; CA-RNF-OPE-02-1).
//
//   KC_URL_DEMO=https://kuntur.pages.dev pnpm exec playwright test fase8-humo-demo
//
// Se omite si falta `KC_URL_DEMO`. En `demo` no existe `/api/prueba` (CS-35) ni Mailpit, asi que
// la compra necesita una cuenta de cliente ya registrada en `demo`: su cookie va en
// `KC_DEMO_SESION` y `KC_DEMO_CSRF` (duda 116). Sin ellas, la compra se omite y quedan
// salud, cartelera y CS-35. El flujo de compra usa los mismos nombres de pantalla que
// `fase3-compra.spec.ts` y elige la primera funcion con asientos libres de la cartelera.
import { test, expect, type Page } from '@playwright/test';

const DEMO = (process.env.KC_URL_DEMO ?? '').replace(/\/$/, '');
const SESION = process.env.KC_DEMO_SESION ?? '';
const CSRF = process.env.KC_DEMO_CSRF ?? '';

test.skip(!DEMO, 'defina KC_URL_DEMO (entorno demo de T-055)');
// Render se duerme a los 15 min: el primer acceso puede tardar ~1 min (E11 §3).
test.setTimeout(300_000);

test('E11 §5.3 salud/listo responde en demo (con el despertar de Render)', async ({ request }) => {
  await expect.poll(async () => (await request.get(`${DEMO}/api/v1/salud/listo`, { timeout: 90_000 })).status(),
    { timeout: 180_000, intervals: [5_000] }).toBe(200);
});

test('CS-35 la API de pruebas no existe en demo', async ({ request }) => {
  const r = await request.post(`${DEMO}/api/prueba/reinicio`, { data: { escenario: 'base' } });
  expect(r.status()).toBe(404);
});

test('E11 §5.3 la cartelera carga en demo, con TLS real y la PWA', async ({ page, request }) => {
  const r = await request.get(`${DEMO}/api/v1/cartelera`);
  expect(r.status()).toBe(200);
  const doc = await page.goto(`${DEMO}/`);
  expect(doc?.status()).toBeLessThan(400);
  await expect(page.getByRole('link', { name: /.+/ }).first()).toBeVisible({ timeout: 60_000 });
  const manifiesto = await request.get(`${DEMO}/manifest.webmanifest`);
  expect(manifiesto.status()).toBe(200);
  expect(doc?.headers()['strict-transport-security'], 'HSTS en demo (E10 §8)').toBeTruthy();
});

async function primeraFuncionConLugar(page: Page, request: import('@playwright/test').APIRequestContext) {
  const cartelera = await (await request.get(`${DEMO}/api/v1/cartelera`)).json();
  for (const p of cartelera.peliculas ?? []) {
    for (const f of p.funciones ?? []) {
      const d = await (await request.get(`${DEMO}/api/v1/funciones/${f.id}`)).json();
      if (d.venta_web_abierta && (d.disponibilidad?.libres ?? 0) >= 4 && (d.ambito_fila ?? 'general') === 'general') return d;
    }
  }
  throw new Error('no hay funciones con lugar en demo');
}

test('E11 §5.3 una compra completa con el simulador en demo', async ({ browser, request }) => {
  test.skip(!SESION, 'defina KC_DEMO_SESION y KC_DEMO_CSRF (una cuenta de cliente de demo)');
  const ctx = await browser.newContext();
  await ctx.addCookies([
    { name: 'kc_sesion', value: SESION, url: DEMO, httpOnly: true, secure: true, sameSite: 'Lax' },
    { name: 'kc_csrf', value: CSRF, url: DEMO, secure: true, sameSite: 'Lax' },
  ]);
  const page = await ctx.newPage();
  const fn = await primeraFuncionConLugar(page, request);
  await page.goto(`${DEMO}/funcion/${fn.id}/asientos`);
  // Si hay espera en la fila general, la pantalla pasa sola al mapa (E12 §2).
  const grid = page.getByRole('grid');
  await expect(grid).toBeVisible({ timeout: 120_000 });
  const libre = grid.getByRole('button', { name: /, libre,/ }).first();
  await libre.click();
  await page.getByRole('button', { name: /apartar/i }).click();
  await expect(page).toHaveURL(/\/compra\/entradas/, { timeout: 30_000 });
  await page.getByRole('button', { name: /continuar|siguiente|ir a pagar|pagar/i }).first().click();
  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 30_000 });
  await page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first().click();
  await page.getByLabel(/celular/i).fill('987654321');
  await page.getByLabel(/c[oó]digo/i).fill('123456');
  await page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }).click();
  await expect(page.getByRole('img', { name: /qr/i }).first()).toBeVisible({ timeout: 90_000 });
  await ctx.close();
});
