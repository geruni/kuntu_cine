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
  // isVisible no espera (duda 177 de la implementadora): se espera el enlace antes del clic.
  await expect(enlace).toBeVisible({ timeout: 10_000 });
  await enlace.click();
  const tarjeta = page.getByRole('row').filter({ hasText: /sala 5/i })
    .or(page.locator('li, article, section').filter({ hasText: /sala 5/i })).last();
  await expect(tarjeta).toBeVisible({ timeout: 15_000 });
  // La tabla real muestra "Dentro / capacidad" como "0 / 150"; buscar solo \b0\b podia
  // coincidir con la hora de inicio. textContent junta las celdas ("0 / 1500 %"): sin \b al final.
  await expect(tarjeta).toContainText(/(^|\D)0 \/ 150/);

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
    await expect(tarjeta).toContainText(new RegExp(`(^|\\D)${i + 1} / 150`), { timeout: 3_000 });
  }
  await ctx.close();
});
