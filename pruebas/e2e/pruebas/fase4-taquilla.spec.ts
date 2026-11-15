// Fase 4, T-031: pantalla de taquilla. Criterio de G01: "venta en efectivo
// completa y cierre de caja".
//
// E12 §3: Abrir turno · Venta (funcion → asientos → entradas y cobro, en una
// sola pantalla ancha) · Imprimir o mostrar QR · Cierre con arqueo. Hoy
// /taquilla es un marcador "todavia no esta disponible" y E12 no fija los
// nombres de los controles (duda 49). Se supone: cuadro "Fondo inicial" y
// boton "Abrir turno"; la funcion se elige por un control con "Sala 5"; el
// mapa usa los mismos nombres accesibles que el de la web ("Fila A, asiento
// 1, …"); medio "Efectivo", cuadro "Monto recibido", boton "Cobrar"; el
// resultado muestra el codigo KC-… y el vuelto; "Cerrar turno" con un cuadro
// "Efectivo contado".
//
// Se vende fn_ingreso (hoy, en 10 min, sala 5): la taquilla vende lo del dia y
// su precio depende del dia de la semana, asi que el total se lee de la API.
import { test, expect } from '@playwright/test';
import { reinicio, semilla } from './apoyo';
import { como, entrarComo, sesionPersonal } from './apoyo-fase4';

test.use({ viewport: { width: 1366, height: 800 }, isMobile: false, hasTouch: false }); // "pantalla ancha"

const soles = (t: string) => Number(t); // solo para comparar con lo mostrado; el dinero se verifica como texto

test('T-031 venta en efectivo completa y cierre de caja', async ({ browser, request }) => {
  await reinicio(request);
  const s = await semilla(request);
  const fid = s.funcion('fn_ingreso');
  const cajero = await sesionPersonal(request, 'cajero.lol@prueba.kuntur');
  const sinTurno = await como(request, cajero, 'GET', '/taquilla/turnos/actual');
  expect(sinTurno.cuerpo?.codigo, sinTurno.texto).toBe('TURNO_CAJA_REQUERIDO');

  const ctx = await browser.newContext();
  await entrarComo(ctx, cajero);
  const page = await ctx.newPage();
  await page.goto('/taquilla');

  // Abrir turno
  await page.getByRole('textbox', { name: /fondo/i }).fill('200.00');
  await page.getByRole('button', { name: /abrir turno/i }).click();
  await expect.poll(async () => (await como(request, cajero, 'GET', '/taquilla/turnos/actual')).estado).toBe(200);

  // Venta: funcion → asientos → cobro
  const funcion = page.getByRole('option', { name: /sala 5/i }).or(page.getByRole('button', { name: /sala 5/i }))
    .or(page.getByRole('radio', { name: /sala 5/i })).first();
  const combo = page.getByRole('combobox', { name: /funci[oó]n/i });
  if (await combo.isVisible().catch(() => false)) {
    await combo.selectOption({ label: (await combo.locator('option', { hasText: /sala 5/i }).first().textContent()) ?? '' });
  } else {
    await funcion.click();
  }
  const grilla = page.getByRole('grid');
  await grilla.getByRole('button', { name: /^Fila A, asiento 1,/ }).click();
  await grilla.getByRole('button', { name: /^Fila A, asiento 2,/ }).click();
  await page.getByRole('radio', { name: /efectivo/i }).check();
  await page.getByRole('textbox', { name: /monto recibido|recibido/i }).fill('50.00');
  await page.getByRole('button', { name: /cobrar/i }).click();

  const codigo = page.getByText(/KC-[A-Z0-9]{8}/).first();
  await expect(codigo).toBeVisible({ timeout: 20_000 });
  const cod = ((await codigo.textContent()) ?? '').match(/KC-[A-Z0-9]{8}/)![0];
  const compra = await como(request, cajero, 'GET', `/taquilla/compras?codigo=${cod}`);
  expect(compra.estado, compra.texto).toBe(200);
  const c = compra.cuerpo.compra ?? compra.cuerpo;
  expect(c.estado).toBe('completada');
  expect(c.canal).toBe('taquilla');
  expect(c.funcion.id).toBe(fid);
  expect(c.entradas.map((e: any) => e.asiento_etiqueta).sort()).toEqual(['A-1', 'A-2']);
  const vuelto = (50 - soles(c.total)).toFixed(2);
  await expect(page.getByText(/vuelto/i).first()).toBeVisible();
  await expect(page.getByText(new RegExp(vuelto.replace('.', '[.,]'))).first()).toBeVisible();
  // Imprimir o mostrar QR (E12 §3): un QR por entrada.
  await expect(page.getByRole('img', { name: /qr/i })).toHaveCount(2, { timeout: 10_000 });

  // Cierre con arqueo
  const turno = (await como(request, cajero, 'GET', '/taquilla/turnos/actual')).cuerpo;
  expect(turno.efectivo_esperado).toBe((200 + soles(c.total)).toFixed(2));
  await page.getByRole('button', { name: /cerrar turno|cierre/i }).first().click();
  await expect(page.getByText(new RegExp(turno.efectivo_esperado.replace('.', '[.,]'))).first()).toBeVisible();
  await page.getByRole('textbox', { name: /efectivo contado|contado/i }).fill(turno.efectivo_esperado);
  await page.getByRole('button', { name: /cerrar turno|confirmar/i }).last().click();
  await expect(page.getByText(/cerrad/i).first()).toBeVisible({ timeout: 10_000 });
  const despues = await como(request, cajero, 'GET', '/taquilla/turnos/actual');
  expect(despues.cuerpo?.codigo, despues.texto).toBe('TURNO_CAJA_REQUERIDO');
  await ctx.close();
});
