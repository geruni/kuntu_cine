// Fase 4, T-034: lector de puerta sin conexion.
//
// CA-RF-ING-01-3: sin red, acepta una vigente del manifiesto, rechaza una
//   segunda lectura, rechaza una anulada del manifiesto y un QR con firma
//   invalida; cada decision en <= 1 s (tambien CA-RNF-REN-04-1, parte del lector).
// CA-RF-ING-01-4: sin red, acepta una entrada emitida despues de la descarga
//   del manifiesto; rechaza con ENTRADA_DESCONOCIDA una anterior que no esta en el.
// CA-RF-ING-05-2: la franja de verificacion debe tocarse para seguir.
// Ademas: lo aceptado sin red queda en la cola y se sincroniza al volver la red.
//
// V03 §2: el lector usa la hora del dispositivo; estas pruebas NO mueven el
// reloj de prueba y usan fn_ingreso (ventana de ingreso abierta en tiempo real).
// Por eso el archivo reinicia el escenario y compra todo al empezar: la web
// deja de vender fn_ingreso a los 10 min.
//
// E12 §3 y §8 no fijan la ruta ni los nombres de los controles del lector, y
// hoy /puerta es un marcador "todavia no esta disponible" (duda 49). Se
// supone: area /puerta; registro con un cuadro "Nombre" y un boton
// "Registrar"; eleccion de funciones con una casilla cuyo nombre incluye
// "Sala 5"; un boton para empezar; textos de E12 §8 ("ADELANTE", "YA USADA",
// "Verificar DNI", "En linea", "Sin conexion · N pendientes").
import { test, expect, type APIRequestContext, type Browser, type BrowserContext, type Page } from '@playwright/test';
import { reinicio, semilla } from './apoyo';
import {
  Pintor, clienteConPase, como, comprar, conCargaAlterada, entrarComo, instalarCamara, mostrarQr, pagarConYape,
  permitirCamara, sesionPersonal, vaciarCamara,
} from './apoyo-fase4';

let fnIngreso = '';
let horaIngreso = /./;

/** Hora de inicio en Lima, en 12 h o 24 h ("3:58" o "15:58"), para elegir la casilla de
 *  fn_ingreso: la sala 5 de LOL tiene otra funcion de la semilla que tambien puede entrar
 *  en la lista de la puerta segun la hora del dia (duda 247 de la implementadora). */
function horaDe(iso: string): RegExp {
  const p = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/Lima', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(new Date(iso));
  const h = Number(p.find((x) => x.type === 'hour')!.value);
  const m = p.find((x) => x.type === 'minute')!.value;
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return new RegExp(`(^|\\D)(0?${h12}|${String(h).padStart(2, '0')}):${m}(\\D|$)`);
}
let pintor: Pintor;
const qr: Record<string, Buffer> = {};
const datos: Record<string, any> = {};

const ACEPTADA = /ADELANTE/i;
const MAX_DECISION_MS = 1000; // CA-RF-ING-01-3, V03 §6

test.beforeAll(async ({ browser, request }) => {
  test.setTimeout(300_000);
  await reinicio(request);
  const s = await semilla(request);
  fnIngreso = s.funcion('fn_ingreso');
  horaIngreso = horaDe((await (await request.get(`/api/v1/funciones/${fnIngreso}`)).json()).inicia_en);
  // Todo lo de fn_ingreso se compra ya (la venta web cierra al iniciar, en 10 min).
  // Asientos en el borde de cada segmento: ninguno deja otro aislado (RN-11).
  datos.vigente = await comprar(request, fnIngreso, ['A-1']);
  datos.segunda = await comprar(request, fnIngreso, ['A-4']);
  datos.mayor = await comprar(request, fnIngreso, ['B-1'], ['adulto_mayor']);
  datos.trasMayor = await comprar(request, fnIngreso, ['B-4']);
  datos.desconocida = await comprar(request, fnIngreso, ['D-1']);
  datos.reventa = await comprar(request, fnIngreso, ['D-4']);
  pintor = await Pintor.crear(browser, request, s.funcion('fn_normal'), 'J-5');
  for (const [nombre, d] of Object.entries(datos)) qr[nombre] = await pintor.imagen(d.entradas[0].token_qr);
  qr.falsa = await pintor.imagen(conCargaAlterada(datos.segunda.entradas[0].token_qr));
});

test.afterAll(async () => { await pintor?.cerrar(); });

// --- el lector en el navegador ----------------------------------------------------------------
async function abrirLector(
  browser: Browser, request: APIRequestContext, nombre: string, preparar?: (c: BrowserContext) => Promise<void>,
) {
  const ctx = await browser.newContext();
  await instalarCamara(ctx);
  if (preparar) await preparar(ctx);
  await permitirCamara(ctx, browser.browserType().name()); // solo Chromium (duda 191)
  await entrarComo(ctx, await sesionPersonal(request, 'ingreso.lol@prueba.kuntur'));
  const page = await ctx.newPage();
  await page.goto('/puerta');
  // E12 §7: el area puerta se precarga entera; se da hasta 10 s al service worker.
  await page.evaluate(() => Promise.race([navigator.serviceWorker?.ready, new Promise((r) => setTimeout(r, 10_000))]));
  // `isVisible({timeout})` no espera (duda 177): si el formulario aun no se dibujo, la
  // prueba se saltaba el registro y la casilla "Sala 5" no aparecia nunca (es la
  // falla de Firefox de la duda 192). Se espera a que aparezca una de las dos pantallas.
  const registrar = page.getByRole('button', { name: /registrar/i });
  const casilla = page.getByRole('checkbox', { name: /sala 5/i }).filter({ hasText: horaIngreso })
    .or(page.getByRole('checkbox', { name: /sala 5/i }).and(page.getByRole('checkbox', { name: horaIngreso }))).first();
  await expect(registrar.or(casilla).first()).toBeVisible({ timeout: 20_000 });
  if (await registrar.isVisible()) {
    await page.getByRole('textbox', { name: /nombre/i }).fill(nombre);
    await registrar.click();
  }
  const manifiesto = page.waitForResponse((r) => r.url().includes('/api/v1/ingreso/manifiesto') && r.ok(), { timeout: 30_000 });
  await casilla.check();
  await page.getByRole('button', { name: /^empezar$/i }).click(); // nombre real de la pantalla (T-034)
  await manifiesto;
  await expect(page.getByText(/en l[ií]nea/i).first()).toBeVisible({ timeout: 15_000 });
  return { ctx, page };
}

async function sinRed(ctx: BrowserContext, page: Page) {
  await ctx.setOffline(true);
  await expect(page.getByText(/sin conexi[oó]n/i).first()).toBeVisible({ timeout: 15_000 });
}

/** Muestra un QR a la camara y espera la decision; devuelve los ms hasta verla. */
async function leer(page: Page, png: Buffer, esperado: RegExp): Promise<number> {
  // El tiempo corre desde que el QR esta frente a la camara: pasar los pixeles
  // a la pagina (unos cientos de KB) no es parte de la decision del lector.
  await mostrarQr(page, png);
  const t0 = Date.now();
  await expect(page.getByText(esperado).first()).toBeVisible({ timeout: 10_000 });
  const ms = Date.now() - t0;
  await vaciarCamara(page);
  return ms;
}

/** Cierra el resultado a pantalla completa (por tiempo o tocandolo). */
async function siguiente(page: Page, resultado: RegExp) {
  const visible = page.getByText(resultado).first();
  if (await visible.isVisible().catch(() => false)) {
    await page.waitForTimeout(300);
    if (await visible.isVisible().catch(() => false)) await visible.click().catch(() => {});
  }
  await expect(visible).toBeHidden({ timeout: 10_000 });
}

async function estadoEntrada(request: APIRequestContext, d: any): Promise<string> {
  const r = await como(request, d.cliente, 'GET', `/compras/${d.compra.id}`);
  const compra = r.cuerpo.compra ?? r.cuerpo;
  return compra.entradas.find((e: any) => e.id === d.entradas[0].id).estado;
}

// --- CA-RF-ING-01-3 y sincronizacion al volver la red ---------------------------------------------
test('CA-RF-ING-01-3 sin red: vigente, segunda lectura y firma invalida, cada una en <= 1 s; luego sincroniza', async ({ browser, request }) => {
  const { ctx, page } = await abrirLector(browser, request, 'Puerta E2E 1');
  await sinRed(ctx, page);
  const tiempos: number[] = [];

  tiempos.push(await leer(page, qr.vigente, ACEPTADA));
  await expect(page.getByText(/A-1/).first()).toBeVisible();
  await siguiente(page, ACEPTADA);
  await expect(page.getByText(/1\s+pendiente/i).first()).toBeVisible();

  tiempos.push(await leer(page, qr.vigente, /ya usada/i));
  await siguiente(page, /ya usada/i);

  tiempos.push(await leer(page, qr.falsa, /firma|inv[aá]lid|falsa|no es v[aá]lid/i));
  await siguiente(page, /firma|inv[aá]lid|falsa|no es v[aá]lid/i);

  for (const ms of tiempos) expect(ms, `decisiones en ms: ${tiempos.join(', ')}`).toBeLessThanOrEqual(MAX_DECISION_MS);
  expect(await estadoEntrada(request, datos.vigente), 'sin red, el servidor aun no sabe del ingreso').toBe('vigente');

  await ctx.setOffline(false);
  await expect(page.getByText(/en l[ií]nea/i).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/[1-9]\d*\s+pendiente/i)).toHaveCount(0, { timeout: 30_000 });
  await expect.poll(() => estadoEntrada(request, datos.vigente), { timeout: 30_000 }).toBe('usada');
  expect(await estadoEntrada(request, datos.segunda), 'el QR falso no uso la entrada original').toBe('vigente');
  await ctx.close();
});

test('CA-RF-ING-01-3 sin red: rechaza una entrada anulada del manifiesto (espera T-040)', async ({ browser, request }) => {
  // La unica forma de anular una entrada de fn_ingreso a menos de 2 h de su inicio
  // es revenderla (RN-31; la cancelacion cierra a los 120 min, RN-27): la original
  // queda `anulada` (E05 §2.2). Espera T-040 (reventa).
  const original = datos.reventa;
  const oferta = await como(request, original.cliente, 'POST', '/reventas', { entrada_id: original.entradas[0].id, precio: original.entradas[0].precio });
  expect(oferta.estado, oferta.texto).toBe(201);
  const comprador = await clienteConPase(request, fnIngreso, 'e2e-revende');
  const compra = await como(request, comprador, 'POST', `/reventas/${(oferta.cuerpo.oferta ?? oferta.cuerpo).id}/compras`, { comprobante: { tipo: 'boleta', dni: null } });
  expect(compra.estado, compra.texto).toBe(201);
  const pago = await pagarConYape(request, comprador, (compra.cuerpo.compra ?? compra.cuerpo).id);
  expect(pago.estado, pago.texto).toBe(200);
  await expect.poll(() => estadoEntrada(request, original), { timeout: 30_000 }).toBe('anulada');
  const { ctx, page } = await abrirLector(browser, request, 'Puerta E2E 2');
  await sinRed(ctx, page);
  await leer(page, qr.reventa, /anulad/i);
  await ctx.close();
});

// --- CA-RF-ING-01-4 (CB-42) -------------------------------------------------------------------------
test('CA-RF-ING-01-4 sin red: emitida despues del manifiesto se acepta; anterior y ausente da ENTRADA_DESCONOCIDA', async ({ browser, request }) => {
  // El lector recibe un manifiesto sin la entrada `ausente`, que se emitio antes
  // de la descarga: para el lector es anterior y desconocida (E09 §10.2).
  const ausente = datos.desconocida.entradas[0].id;
  const { ctx, page } = await abrirLector(browser, request, 'Puerta E2E 3', async (c) => {
    await c.route('**/api/v1/ingreso/manifiesto**', async (ruta) => {
      const r = await ruta.fetch();
      const m = await r.json();
      for (const f of m.funciones ?? []) f.entradas = (f.entradas ?? []).filter((e: any) => e.id !== ausente);
      await ruta.fulfill({ response: r, json: m });
    });
  });
  await sinRed(ctx, page);

  const nueva = await comprar(request, fnIngreso, ['C-1']); // emitida despues de la descarga
  const pngNueva = await pintor.imagen(nueva.entradas[0].token_qr);
  expect(await leer(page, pngNueva, ACEPTADA)).toBeLessThanOrEqual(MAX_DECISION_MS);
  await siguiente(page, ACEPTADA);

  expect(await leer(page, qr.desconocida, /desconocid|supervisor/i)).toBeLessThanOrEqual(MAX_DECISION_MS);
  await ctx.close();
});

// --- CA-RF-ING-05-2 (CB-48) -------------------------------------------------------------------------
test('CA-RF-ING-05-2 sin red: la franja de verificacion debe tocarse para seguir', async ({ browser, request }) => {
  const { ctx, page } = await abrirLector(browser, request, 'Puerta E2E 4');
  await sinRed(ctx, page);
  await leer(page, qr.mayor, ACEPTADA);
  const franja = page.getByText(/verificar (dni|documento)/i).first();
  await expect(franja).toBeVisible();

  // Sin tocar la franja, otra lectura no avanza.
  await mostrarQr(page, qr.trasMayor);
  await page.waitForTimeout(2000);
  await expect(franja).toBeVisible();
  await expect(page.getByText(/B-4/)).toHaveCount(0);
  await vaciarCamara(page);

  await franja.click();
  await expect(franja).toBeHidden({ timeout: 5_000 });
  await siguiente(page, ACEPTADA);
  await leer(page, qr.trasMayor, ACEPTADA);
  await expect(page.getByText(/B-4/).first()).toBeVisible();
  await ctx.close();
});
