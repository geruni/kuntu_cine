// Fase 2, T-020: mapa de asientos en la web.
//
// CA-RF-CLI-03-2 (parte web): al recibir `resincronizar` la app pide la
// instantanea, y un `asientos.cambiados` con `version` menor o igual a la local
// no cambia el mapa (E08 §3.3). Para controlar exactamente que mensajes llegan,
// la prueba reemplaza la respuesta de `GET /api/v1/eventos` (solo la primera
// conexion con el canal `funcion:<id>`; las siguientes con ese canal se cortan,
// asi no llega otro `resincronizar`; las de otros canales van al servidor).
//
// CA-RNF-USA-03-2 (parte del mapa): nombre accesible con fila, numero, estado
// y precio; flechas, Inicio, Fin y Espacio (E12 §4). El flujo completo hasta
// pagar se prueba en la fase 3.
import { test, expect, type BrowserContext, type APIRequestContext, type Page } from '@playwright/test';
import { API, cabecerasModificar, prueba, reinicio } from './apoyo';

const BASE = process.env.KC_URL_PUBLICA ?? 'https://localhost:8443';

type Asiento = { id: string; etiqueta: string; fila: string; columna: number };
type Funcion = { funcion_id: string; ambito_fila: string; asientos: Asiento[] };

let dia = 30;
async function funcionNueva(req: APIRequestContext): Promise<Funcion> {
  dia += 1;
  return prueba<Funcion>(req, 'POST', '/funciones', {
    pelicula: 'andes', sede_codigo: 'LOL', sala_numero: 1, inicia_en_seg: dia * 86400 + 3600, estado: 'en_venta',
  });
}

function limpiar(valor: string, nombre: string): string {
  const v = valor.startsWith(`${nombre}=`) ? valor.slice(nombre.length + 1) : valor;
  return v.split(';')[0];
}

/** Cliente con sesion (API de apoyo) y pase para el ambito de la funcion. */
async function clienteConPase(req: APIRequestContext, fn: Funcion, prefijo: string) {
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const s = items[0];
  await prueba(req, 'POST', '/pases', { ambito: fn.ambito_fila ?? 'general', cuenta_ids: [s.cuenta_id] });
  return { cuentaId: s.cuenta_id as string, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf ?? '', 'kc_csrf') };
}

async function entrarComo(ctx: BrowserContext, c: { sesion: string; csrf: string }) {
  await ctx.addCookies([
    { name: 'kc_sesion', value: c.sesion, url: BASE, httpOnly: true, secure: true, sameSite: 'Lax' },
    { name: 'kc_csrf', value: c.csrf, url: BASE, secure: true, sameSite: 'Lax' },
  ]);
}

/** Peticion a la API publica como ese cliente (sin pasar por el navegador). */
async function comoCliente(req: APIRequestContext, c: { sesion: string; csrf: string }, metodo: 'POST' | 'DELETE', ruta: string, datos?: unknown) {
  return req.fetch(`${API}${ruta}`, {
    method: metodo,
    data: datos,
    headers: { ...cabecerasModificar(c.csrf), Cookie: `kc_sesion=${c.sesion}; kc_csrf=${c.csrf}` },
  });
}

const id = (fn: Funcion, etiqueta: string) => fn.asientos.find((a) => a.etiqueta === etiqueta)!.id;
const asiento = (page: Page, fila: string, numero: number) =>
  page.getByRole('grid').getByRole('button', { name: new RegExp(`^Fila ${fila}, asiento ${numero},`) });

test('CA-RF-CLI-03-2 resincronizar pide la instantanea y una version vieja no cambia el mapa', async ({ browser, request }) => {
  await reinicio(request, 'base');
  const fn = await funcionNueva(request);
  const otro = await clienteConPase(request, fn, 'e2e-otro');
  // C-1 queda libre pero con version 2 (apartar y soltar): un mensaje con version 1 es viejo.
  let r = await comoCliente(request, otro, 'POST', '/apartados', { funcion_id: fn.funcion_id, asiento_ids: [id(fn, 'C-1')] });
  expect(r.status(), await r.text()).toBe(201);
  const ap = await r.json();
  r = await comoCliente(request, otro, 'DELETE', `/apartados/${(ap.apartado ?? ap).id}`);
  expect(r.status()).toBe(204);

  const cliente = await clienteConPase(request, fn, 'e2e-mapa');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();

  let conexiones = 0;
  const canal = `funcion:${fn.funcion_id}`;
  await page.route('**/api/v1/eventos**', async (ruta) => {
    // Solo se simula la conexion que lleva el canal de la funcion (`?canal=`, E08 §3); otras
    // (p. ej. `cuenta:<id>`) siguen al servidor (duda 360 de la implementadora).
    const canales = new URL(ruta.request().url()).searchParams.getAll('canal');
    if (!canales.includes(canal)) return ruta.continue();
    conexiones += 1;
    if (conexiones > 1) return ruta.abort();
    const ev = (nombre: string, datos: object) => `event: ${nombre}\ndata: ${JSON.stringify({ canal, ...datos })}\n\n`;
    await ruta.fulfill({
      status: 200,
      headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store' },
      body:
        ev('resincronizar', { motivo: 'conexion' }) +
        ev('asientos.cambiados', { cambios: [{ asiento_id: id(fn, 'C-1'), estado: 'apartado', version: 1 }] }) +
        ev('asientos.cambiados', { cambios: [{ asiento_id: id(fn, 'D-1'), estado: 'apartado', version: 1 }] }),
    });
  });
  const mapas: number[] = [];
  page.on('request', (p) => { if (/\/funciones\/[^/]+\/mapa/.test(p.url())) mapas.push(Date.now()); });

  await page.goto(`/funcion/${fn.funcion_id}/asientos`);
  await expect.poll(() => conexiones, { timeout: 15_000 }).toBeGreaterThan(0);
  await expect.poll(() => mapas.length, { timeout: 15_000 }).toBeGreaterThan(0);
  // D-1 tenia version 0: el cambio con version 1 se aplica (control positivo).
  await expect(asiento(page, 'D', 1)).toHaveAccessibleName(/apartado/i, { timeout: 10_000 });
  // C-1 tiene version 2: el cambio con version 1 se ignora.
  await expect(asiento(page, 'C', 1)).toHaveAccessibleName(/, libre,/);
  await ctx.close();
});

test('CA-RNF-USA-03-2 (mapa) nombre accesible y manejo con teclado', async ({ browser, request }) => {
  await reinicio(request, 'base');
  const fn = await funcionNueva(request);
  const otro = await clienteConPase(request, fn, 'e2e-ocupa');
  const r = await comoCliente(request, otro, 'POST', '/apartados', { funcion_id: fn.funcion_id, asiento_ids: [id(fn, 'A-15')] });
  expect(r.status(), await r.text()).toBe(201);

  const cliente = await clienteConPase(request, fn, 'e2e-teclado');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  await page.goto(`/funcion/${fn.funcion_id}/asientos`);

  const grid = page.getByRole('grid');
  await expect(grid).toBeVisible({ timeout: 15_000 });
  await expect(grid.getByRole('row')).toHaveCount(10); // filas A a J (V03 §3.2)
  // E12 §4: "Fila F, asiento 12, libre, S/ 22.00"
  await expect(asiento(page, 'F', 12)).toHaveAccessibleName(/^Fila F, asiento 12, libre, S\/ \d+\.\d{2}$/);
  await expect(asiento(page, 'A', 15)).toHaveAccessibleName(/^Fila A, asiento 15, apartado por otra persona/);

  // Una sola parada de tabulacion: al entrar al mapa, las flechas mueven el foco.
  await asiento(page, 'F', 5).focus();
  await page.keyboard.press('ArrowRight');
  await expect(asiento(page, 'F', 6)).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(asiento(page, 'G', 6)).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('ArrowLeft');
  await expect(asiento(page, 'F', 5)).toBeFocused();
  await page.keyboard.press('End');
  await expect(asiento(page, 'F', 15)).toBeFocused();
  await page.keyboard.press('Home');
  await expect(asiento(page, 'F', 1)).toBeFocused();

  await page.keyboard.press('Space');
  await expect(asiento(page, 'F', 1)).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('Enter');
  await expect(asiento(page, 'F', 1)).toHaveAttribute('aria-pressed', 'false');
  // Los asientos de un mismo mapa no son paradas de tabulacion separadas.
  const tabulables = await grid.locator('button:not([tabindex="-1"])').count();
  expect(tabulables).toBe(1);
  await ctx.close();
});
