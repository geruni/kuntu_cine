// Fase 7, T-051: CA-RF-CLI-14-1 completo en pantalla. "GET /yo/notificaciones contiene un aviso
// por cada situacion de E08 §2 que le corresponde (compra completada, funcion cancelada, reventa
// vendida) y llega `notificacion.nueva` por SSE". En la web: la bandeja muestra los tres avisos,
// uno nuevo aparece sin recargar (el canal `cuenta:<id>`, E08 §2 regla 2) y marcarlo como leido
// llega a la API.
//
// Supuestos (E12 §3 "Notificaciones"; duda 97): un enlace /notificaciones/ en el encabezado del
// cliente (con el numero de no leidas en su nombre) que lleva a /notificaciones; cada aviso es
// un `listitem` o `article` con su titulo; se marca leido al abrirlo o con /marcar.*le[ií]d/.
// Se espera el estado en la API (duda 293); sin `page.reload` (duda 231).
import { test, expect, type APIRequestContext } from '@playwright/test';
import { prueba, reinicio } from './apoyo';
import { clienteConPase, como, entrarComo, pagarConYape, sesionPersonal, type Sesion } from './apoyo-fase4';

async function notificaciones(req: APIRequestContext, s: Sesion) {
  const r = await como(req, s, 'GET', '/yo/notificaciones?limite=200');
  expect(r.estado, r.texto).toBe(200);
  return r.cuerpo as { items: any[]; no_leidas: number };
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
});

test('CA-RF-CLI-14-1 la bandeja muestra compra, reventa vendida y funcion cancelada; la nueva llega en vivo', async ({ browser, request }) => {
  test.setTimeout(180_000);
  // Una funcion propia, lejos de la cartelera (V03 §2).
  const fn = await prueba<any>(request, 'POST', '/funciones', {
    pelicula: 'andes', sede_codigo: 'LOL', sala_numero: 7, inicia_en_seg: 34 * 86400 + 3600, estado: 'en_venta',
  });
  const fid = String(fn.funcion_id);
  const yo = await clienteConPase(request, fid, 'e2e-bandeja');
  const hecha = await prueba<any>(request, 'POST', '/compras-completadas', { cuenta_id: yo.cuentaId, funcion_id: fid, etiquetas: ['A-1', 'A-2'] });
  const compra = hecha.compra ?? hecha;
  expect(compra.estado).toBe('completada');

  // Reventa vendida: publica A-2 y otro cliente la compra.
  const a2 = compra.entradas.find((e: any) => e.asiento_etiqueta === 'A-2');
  // RN-31: a lo sumo lo pagado (el precio depende del dia de la funcion).
  const oferta = await como(request, yo, 'POST', '/reventas', { entrada_id: a2.id, precio: a2.precio });
  expect(oferta.estado, oferta.texto).toBe(201);
  const comprador = await clienteConPase(request, fid, 'e2e-bandeja-compra');
  const reserva = await como(request, comprador, 'POST', `/reventas/${(oferta.cuerpo.oferta ?? oferta.cuerpo).id}/compras`, { comprobante: { tipo: 'boleta', dni: null } });
  expect(reserva.estado, reserva.texto).toBe(201);
  const pago = await pagarConYape(request, comprador, (reserva.cuerpo.compra ?? reserva.cuerpo).id);
  expect(pago.estado, pago.texto).toBe(200);
  await prueba(request, 'POST', '/trabajos/despachar_outbox');
  await expect.poll(async () => (await notificaciones(request, yo)).items.length, { timeout: 30_000 }).toBeGreaterThanOrEqual(2);

  // La bandeja en pantalla.
  const ctx = await browser.newContext();
  await entrarComo(ctx, yo);
  const page = await ctx.newPage();
  await page.goto('/');
  await page.getByRole('link', { name: /notificaciones/i }).first().click({ timeout: 15_000 });
  await expect(page).toHaveURL(/\/notificaciones/);
  const avisos = page.getByRole('main').getByRole('listitem').or(page.getByRole('main').getByRole('article'));
  const antes = await notificaciones(request, yo);
  await expect(avisos).toHaveCount(antes.items.length, { timeout: 15_000 });
  for (const n of antes.items) await expect(page.getByText(n.titulo).first()).toBeVisible();

  // Funcion cancelada: el aviso llega en vivo, sin recargar (SSE `notificacion.nueva`).
  const ope = await sesionPersonal(request, 'operaciones.lol@prueba.kuntur');
  const r = await como(request, ope, 'POST', `/admin/funciones/${fid}/cancelacion`, { motivo: 'Falla del proyector de la sala' });
  expect(r.estado, r.texto).toBe(202);
  await prueba(request, 'POST', '/trabajos/despachar_outbox');
  let despues = antes;
  await expect.poll(async () => { despues = await notificaciones(request, yo); return despues.items.length; }, { timeout: 30_000 })
    .toBeGreaterThan(antes.items.length);
  const nueva = despues.items.find((n: any) => !antes.items.some((a: any) => a.id === n.id))!;
  await expect(page.getByText(nueva.titulo).first()).toBeVisible({ timeout: 10_000 });
  await expect(avisos).toHaveCount(despues.items.length);
  // Las tres situaciones de E08 §2 (por titulo o tipo; los valores de `tipo` no estan fijados, duda 30).
  const textos = despues.items.map((n: any) => `${n.tipo} ${n.titulo}`.toLowerCase()).join(' | ');
  for (const patron of [/compra/, /revend|reventa/, /cancel/]) expect(textos).toMatch(patron);

  // Marcarla como leida desde la pantalla llega a la API.
  const noLeidas = despues.no_leidas;
  const item = avisos.filter({ hasText: nueva.titulo }).first();
  const marcar = item.getByRole('button', { name: /marcar.*le[ií]d|le[ií]da/i });
  if (await marcar.count()) await marcar.first().click();
  else await item.click();
  await expect.poll(async () => (await notificaciones(request, yo)).items.find((n: any) => n.id === nueva.id)?.leida_en ?? null,
    { timeout: 15_000 }).not.toBeNull();
  expect((await notificaciones(request, yo)).no_leidas).toBe(noLeidas - 1);
  await ctx.close();
});
