// Fase 7, T-048 y T-051: pantallas de privacidad de E12 §11 y el enlace a la politica de
// cancelacion desde la pantalla de pago (CA-RNF-LEG-04-1).
//
// E12 §11 fija los controles: en el registro, dos casillas obligatorias y separadas, sin marcar
// ("Acepto los terminos y condiciones", "Acepto la politica de privacidad"), cada una con enlace
// al texto, una casilla opcional para marketing y "Soy mayor de 18 años"; en "Mi cuenta →
// Privacidad", un interruptor de marketing, "Descargar mis datos" y "Borrar mi cuenta" (que
// explica que se conservan los comprobantes por obligacion tributaria). Lo demas (ruta
// /cuenta, el codigo pedido para borrar, el boton de confirmacion) es supuesto (duda 97).
// El estado se comprueba en la API (duda 293); sin `page.reload` (duda 231).
import { test, expect, type Page, type APIRequestContext } from '@playwright/test';
import { prueba, reinicio, ultimoCodigo } from './apoyo';
import { clienteConPase, como, entrarComo, type Sesion } from './apoyo-fase4';

async function irAPrivacidad(page: Page) {
  await page.goto('/');
  await page.getByRole('link', { name: /mi cuenta|hola,/i }).first().click({ timeout: 15_000 });
  // Dentro de "Secciones de mi cuenta": el enlace del encabezado lleva el nombre del cliente y
  // podria contener "privacidad" (duda 352 de la implementadora).
  const secciones = page.getByRole('navigation', { name: /secciones de mi cuenta/i });
  await secciones.getByRole('link', { name: /privacidad/i }).or(secciones.getByRole('tab', { name: /privacidad/i })).first().click();
  await expect(page.getByRole('button', { name: /descargar mis datos/i })).toBeVisible({ timeout: 15_000 });
}

async function consentimientos(req: APIRequestContext, s: Sesion) {
  return (await como(req, s, 'GET', '/yo/consentimientos')).cuerpo;
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
});

test('E12 §11 registro: terminos y privacidad separados, obligatorios y sin marcar; marketing opcional', async ({ page }) => {
  const correo = `e2e-consent-${Date.now().toString(36)}@prueba.kuntur`;
  // Nombres reales del ingreso (E2E de la fase 1).
  await page.goto('/');
  await page.getByRole('link', { name: /ingresar|iniciar sesi[oó]n/i }).or(page.getByRole('button', { name: /ingresar|iniciar sesi[oó]n/i })).first().click();
  await page.getByLabel(/correo/i).fill(correo);
  await page.getByRole('button', { name: /c[oó]digo|continuar|enviar/i }).first().click();
  await page.getByLabel(/c[oó]digo/i).fill(await ultimoCodigo(page.request, correo));
  await page.getByRole('button', { name: /ingresar|verificar|continuar|entrar/i }).first().click();

  const terminos = page.getByRole('checkbox', { name: /acepto los t[eé]rminos y condiciones/i });
  const privacidad = page.getByRole('checkbox', { name: /acepto la pol[ií]tica de privacidad/i });
  const marketing = page.getByRole('checkbox', { name: /marketing|promoci|novedad|publicidad|ofertas/i });
  const mayor = page.getByRole('checkbox', { name: /soy mayor de 18/i });
  await expect(terminos).toBeVisible({ timeout: 15_000 });
  for (const c of [terminos, privacidad, marketing, mayor]) await expect(c).not.toBeChecked();
  await expect(page.getByRole('link', { name: /t[eé]rminos/i }).first()).toBeVisible();
  await expect(page.getByRole('link', { name: /pol[ií]tica de privacidad/i }).first()).toBeVisible();

  await page.getByLabel(/nombre/i).fill('Persona de Prueba');
  await mayor.check();
  await terminos.check();
  // Sin privacidad no se registra (casillas separadas: una no cubre a la otra).
  await page.getByRole('button', { name: /crear|registr|continuar/i }).first().click();
  await expect(page.getByRole('checkbox', { name: /acepto la pol[ií]tica de privacidad/i })).toBeVisible();
  const yo = await page.request.get('/api/v1/yo');
  expect(yo.status(), 'sin aceptar la privacidad no hay cuenta').toBe(401);
  await privacidad.check();
  await page.getByRole('button', { name: /crear|registr|continuar/i }).first().click();
  await expect.poll(async () => (await page.request.get('/api/v1/yo')).status(), { timeout: 15_000 }).toBe(200);
  const c = await (await page.request.get('/api/v1/yo/consentimientos')).json();
  expect(c.marketing.otorgado, 'marketing sin marcar = no otorgado').toBe(false);
});

test('E12 §11 Mi cuenta → Privacidad: marketing, descargar mis datos y la explicacion del borrado', async ({ browser, request }) => {
  const fn = await prueba<any>(request, 'POST', '/funciones', {
    pelicula: 'quipu', sede_codigo: 'LOL', sala_numero: 6, inicia_en_seg: 35 * 86400 + 3600, estado: 'en_venta',
  });
  const s = await clienteConPase(request, String(fn.funcion_id), 'e2e-priv-datos');
  const hecha = await prueba<any>(request, 'POST', '/compras-completadas', { cuenta_id: s.cuentaId, funcion_id: fn.funcion_id, etiquetas: ['A-1'] });
  const ctx = await browser.newContext();
  await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await irAPrivacidad(page);

  // Interruptor de marketing (RF-CLI-20): cambia solo marketing.
  const antes = await consentimientos(request, s);
  const interruptor = page.getByRole('switch', { name: /marketing|promociones|novedades/i })
    .or(page.getByRole('checkbox', { name: /marketing|promociones|novedades/i })).first();
  await interruptor.click();
  await expect.poll(async () => (await consentimientos(request, s)).marketing.otorgado, { timeout: 10_000 })
    .toBe(!antes.marketing.otorgado);
  const despues = await consentimientos(request, s);
  expect(despues.terminos, 'retirar marketing no toca terminos (CA-RF-CLI-20-1)').toEqual(antes.terminos);

  // Descargar mis datos: un archivo JSON con su compra.
  const [descarga] = await Promise.all([
    page.waitForEvent('download', { timeout: 15_000 }),
    page.getByRole('button', { name: /descargar mis datos/i }).click(),
  ]);
  const ruta = await descarga.path();
  const texto = ruta ? (await import('node:fs')).readFileSync(ruta, 'utf-8') : '';
  expect(texto).toContain((hecha.compra ?? hecha).codigo);
  expect(texto).toContain(s.correo);

  // Borrar mi cuenta: explica que los comprobantes se conservan por obligacion tributaria.
  await page.getByRole('button', { name: /borrar mi cuenta/i }).click();
  await expect(page.getByText(/comprobantes/i).first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText(/tributari/i).first()).toBeVisible();
  await ctx.close();
});

test('CB-69 y RF-CLI-20: borrar la cuenta desde la pantalla (sin entradas futuras) cierra la sesion', async ({ browser, request }) => {
  const correo = `e2e-borrar-${Date.now().toString(36)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(request, 'POST', '/sesiones', { correos: [correo] });
  const limpiar = (v: string, n: string) => v.replace(`${n}=`, '').split(';')[0];
  const s: Sesion = { cuentaId: items[0].cuenta_id, sesion: limpiar(items[0].cookie_sesion, 'kc_sesion'), csrf: limpiar(items[0].csrf, 'kc_csrf'), correo };
  const ctx = await browser.newContext();
  await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await irAPrivacidad(page);
  await page.getByRole('button', { name: /borrar mi cuenta/i }).click();
  // Se pide un codigo reciente (E10 §2.3): la pantalla lo envia al correo.
  const enviar = page.getByRole('button', { name: /enviar c[oó]digo|recibir c[oó]digo|continuar/i }).first();
  await enviar.click({ timeout: 10_000 });
  await page.getByLabel(/c[oó]digo/i).fill(await ultimoCodigo(request, correo));
  await page.getByRole('button', { name: /borrar (mi cuenta|definitivamente)|confirmar/i }).last().click();
  await expect.poll(async () => (await como(request, s, 'GET', '/yo')).estado, { timeout: 15_000 }).toBe(401);
  await expect(page.getByRole('link', { name: /ingresar/i }).first()).toBeVisible({ timeout: 15_000 });
  await ctx.close();
});

test('CA-RNF-LEG-04-1 la pantalla de pago enlaza la politica de cancelacion (RN-27 a RN-30)', async ({ browser, request }) => {
  const fn = await prueba<any>(request, 'POST', '/funciones', {
    pelicula: 'selva', sede_codigo: 'LOL', sala_numero: 5, inicia_en_seg: 36 * 86400 + 3600, estado: 'en_venta',
  });
  const fid = String(fn.funcion_id);
  const s = await clienteConPase(request, fid, 'e2e-politica');
  const asiento = fn.asientos.find((a: any) => a.etiqueta === 'A-1').id;
  const ap = await como(request, s, 'POST', '/apartados', { funcion_id: fid, asiento_ids: [asiento] });
  expect(ap.estado, ap.texto).toBe(201);
  const c = await como(request, s, 'POST', '/compras', {
    apartado_id: ap.cuerpo.id, items: [{ asiento_id: asiento, tipo_entrada: 'adulto' }],
    comprobante: { tipo: 'boleta', dni: null }, correo_entrega: null,
  });
  expect(c.estado, c.texto).toBe(201);
  const ctx = await browser.newContext();
  await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await page.goto(`/compra/${(c.cuerpo.compra ?? c.cuerpo).id}/pago`);
  const enlace = page.getByRole('link', { name: /pol[ií]tica de cancelaci[oó]n/i });
  await expect(enlace).toBeVisible({ timeout: 15_000 });
  const emergente = page.waitForEvent('popup', { timeout: 5_000 }).catch(() => null);
  await enlace.click();
  const doc = (await emergente) ?? page;
  await expect(doc.getByText(/2 horas|120 minutos/i).first()).toBeVisible({ timeout: 15_000 });
  await expect(doc.getByText(/48 horas|48 h/i).first()).toBeVisible();
  await ctx.close();
});
