// Fase 4, T-035: aforo en vivo del supervisor. Criterio de G01: "el aforo
// cambia en pantalla al validar".
//
// E12 §3 ("Aforo en vivo y lectores (supervisor)") no fija la ruta ni los
// nombres (duda 49). Se supone que el area /gestion tiene un enlace "Aforo" y
// que cada funcion se muestra en una fila o tarjeta con "Sala <n>" y su numero
// `dentro`. El cambio debe verse sin recargar (evento `aforo.actualizado` del
// canal `aforo:<sede_id>`, E08 §3) en <= 2 s (V03 §6), con margen de render.
import { test, expect } from '@playwright/test';
import { reinicio, semilla } from './apoyo';
import { como, comprar, entrarComo, sesionPersonal } from './apoyo-fase4';

test('T-035 el tablero de aforo cambia al validar un ingreso', async ({ browser, request }) => {
  await reinicio(request);
  const s = await semilla(request);
  const fid = s.funcion('fn_ingreso');
  const { entradas } = await comprar(request, fid, ['A-1', 'A-2']);

  const sup = await sesionPersonal(request, 'supervisor.lol@prueba.kuntur');
  const ctx = await browser.newContext();
  await entrarComo(ctx, sup);
  const page = await ctx.newPage();
  await page.goto('/gestion');
  const enlace = page.getByRole('link', { name: /aforo/i }).first();
  if (await enlace.isVisible({ timeout: 10_000 }).catch(() => false)) await enlace.click();
  const tarjeta = page.getByRole('row').filter({ hasText: /sala 5/i })
    .or(page.locator('li, article, section').filter({ hasText: /sala 5/i })).last();
  await expect(tarjeta).toBeVisible({ timeout: 15_000 });
  await expect(tarjeta).toContainText(/\b0\b/);

  // Un lector (por la API) valida dos ingresos.
  const ingreso = await sesionPersonal(request, 'ingreso.lol@prueba.kuntur');
  const dispositivo = crypto.randomUUID();
  expect((await como(request, ingreso, 'POST', '/ingreso/dispositivos', { id: dispositivo, nombre: 'Puerta E2E aforo' })).estado).toBe(201);
  for (const [i, e] of entradas.entries()) {
    const ahora = new Date();
    const r = await como(request, ingreso, 'POST', '/ingreso/validaciones', {
      id: crypto.randomUUID(), dispositivo_id: dispositivo, tipo: 'ingreso', token_qr: e.token_qr,
      funciones_activas: [fid], ocurrida_en: ahora.toISOString(),
      hlc: `${String(ahora.getTime()).padStart(13, '0')}-${String(i).padStart(6, '0')}-${dispositivo}`,
    });
    expect(r.cuerpo?.resultado, r.texto).toBe('aceptada');
    await expect(tarjeta).toContainText(new RegExp(`\\b${i + 1}\\b`), { timeout: 3_000 });
  }
  await ctx.close();
});
