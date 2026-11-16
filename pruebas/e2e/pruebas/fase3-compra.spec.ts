// Fase 3, T-028: pago y mis entradas en la web.
//
// CA-RNF-USA-01-2 y CA-RNF-COM-01-1: compra completa pasando por exactamente 5
// pantallas (E12 §2) con perfil de celular 360 x 640. Con KC_E2E_TODOS=1 corre
// en Chromium, Firefox y WebKit (COM-01-1).
// CA-RNF-SEG-03-2: durante esa compra no hay violaciones de la CSP.
// CA-RNF-USA-03-2: el flujo completo solo con teclado.
// CA-RF-SIS-03-4: mensaje de E12 §6 para PASARELA_NO_DISPONIBLE con la hora del apartado.
// CA-RF-CLI-12-1: mis entradas sin conexion; el QR leido es igual al token_qr.
//
// E12 no fija los nombres de los controles de los pasos 3 y 4 ni la ruta de
// "Mis entradas" (duda 31): se buscan por rol y nombre accesible con
// expresiones amplias. Los del paso 1 se tomaron de la pantalla ya hecha
// (T-014). Los pasos se cuentan por la ruta de E12 §2.
import { test, expect, type APIRequestContext, type BrowserContext, type Page, type Locator } from '@playwright/test';
import jsQR from 'jsqr';
import { PNG } from 'pngjs';
import { API, cabecerasModificar, prueba, reinicio, semilla } from './apoyo';

const BASE = process.env.KC_URL_PUBLICA ?? 'https://localhost:8443';

type Cliente = { cuentaId: string; sesion: string; csrf: string; correo: string };

function limpiar(valor: string, nombre: string): string {
  const v = valor.startsWith(`${nombre}=`) ? valor.slice(nombre.length + 1) : valor;
  return v.split(';')[0];
}

async function clienteConPase(req: APIRequestContext, ambito: string, prefijo: string): Promise<Cliente> {
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const s = items[0];
  await prueba(req, 'POST', '/pases', { ambito, cuenta_ids: [s.cuenta_id] });
  return { cuentaId: s.cuenta_id, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf ?? '', 'kc_csrf'), correo };
}

async function entrarComo(ctx: BrowserContext, c: Cliente) {
  await ctx.addCookies([
    { name: 'kc_sesion', value: c.sesion, url: BASE, httpOnly: true, secure: true, sameSite: 'Lax' },
    { name: 'kc_csrf', value: c.csrf, url: BASE, secure: true, sameSite: 'Lax' },
  ]);
}

async function comoCliente(req: APIRequestContext, c: Cliente, metodo: 'GET' | 'POST', ruta: string, datos?: unknown) {
  const r = await req.fetch(`${API}${ruta}`, {
    method: metodo,
    data: datos,
    headers: { ...cabecerasModificar(c.csrf), Cookie: `kc_sesion=${c.sesion}; kc_csrf=${c.csrf}` },
  });
  expect(r.ok(), `${metodo} ${ruta} -> ${r.status()} ${await r.text()}`).toBeTruthy();
  return r.json();
}

// --- pasos (E12 §2) --------------------------------------------------------------
const PASOS: [string, RegExp][] = [
  ['funcion', /^\/pelicula\/[^/]+\/?$/],
  ['asientos', /^\/funcion\/[^/]+\/asientos\/?$/],
  ['entradas', /^\/compra\/entradas\/?$/],
  ['pago', /^\/compra\/[^/]+\/pago\/?$/],
  ['confirmacion', /^\/compra\/(?!entradas)[^/]+\/?$/],
];

function registrarPantallas(page: Page): string[] {
  const vistas: string[] = [];
  page.on('framenavigated', (f) => {
    if (f !== page.mainFrame()) return;
    const ruta = new URL(f.url()).pathname;
    const paso = PASOS.find(([, re]) => re.test(ruta))?.[0] ?? `otra:${ruta}`;
    if (vistas[vistas.length - 1] !== paso) vistas.push(paso);
  });
  return vistas;
}

async function vigilarCsp(ctx: BrowserContext, page: Page): Promise<string[]> {
  const violaciones: string[] = [];
  await ctx.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => {
      (window as any).__csp = [...((window as any).__csp ?? []), `${e.violatedDirective} ${e.blockedURI}`];
    });
  });
  page.on('console', (m) => {
    if (/content.security.policy/i.test(m.text())) violaciones.push(m.text());
  });
  return violaciones;
}

const asiento = (page: Page, fila: string, numero: number) =>
  page.getByRole('grid').getByRole('button', { name: new RegExp(`^Fila ${fila}, asiento ${numero},`) });

async function datosDePrueba(req: APIRequestContext) {
  await reinicio(req, 'base');
  const s = await semilla(req);
  const fid = s.funcion('fn_normal');
  const andes = s.pelicula('andes');
  const detalle = await (await req.get(`${API}/funciones/${fid}`)).json();
  return { fid, andes, iniciaEn: String(detalle.inicia_en), ambito: String(detalle.ambito_fila ?? 'general') };
}

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/** Paso 1 (E12 §2): combo "Sede", grupo "Dia" y grupo "Horario" de la ficha.
 *  Elige Los Olivos y el dia de la funcion; devuelve el boton de su horario
 *  (fn_normal: 5:00 p. m., sala 1) y devuelve el enlace "Elegir asientos".
 *  Con `teclado`, todo se elige con el teclado. */
async function horarioDeFuncion(page: Page, iniciaEn: string, teclado = false): Promise<Locator> {
  const lima = new Date(new Date(iniciaEn).toLocaleString('en-US', { timeZone: 'America/Lima' }));
  const dia = new RegExp(`\\b${lima.getDate()} ${MESES[lima.getMonth()]}$`);
  const sede = page.getByRole('combobox', { name: /sede/i });
  await expect(sede).toBeVisible({ timeout: 15_000 });
  const botonDia = page.getByRole('group', { name: /d[ií]a/i }).getByRole('button', { name: dia });
  if (teclado) {
    await tabHasta(page, sede);
    await sede.selectOption({ label: 'Los Olivos' }); // un <select> nativo cambia con flechas; selectOption no usa el raton
    await tabHasta(page, botonDia);
    await page.keyboard.press('Enter');
  } else {
    await sede.selectOption({ label: 'Los Olivos' });
    await botonDia.click();
  }
  const horario = page.getByRole('group', { name: /horario/i })
    .getByRole('button', { name: /^5:00 p\. m\..*Sala 1\b/ });
  await expect(horario).toBeVisible({ timeout: 15_000 });
  if (teclado) {
    await tabHasta(page, horario);
    await page.keyboard.press('Enter');
  } else {
    await horario.click();
  }
  // El resumen "Tu funcion" ofrece el enlace al paso 2.
  const elegir = page.getByRole('link', { name: /elegir asientos/i });
  await expect(elegir).toBeVisible({ timeout: 10_000 });
  return elegir;
}

// --- CA-RNF-USA-01-2, CA-RNF-COM-01-1, CA-RNF-SEG-03-2 -----------------------------------
test('CA-RNF-USA-01-2 CA-RNF-COM-01-1 CA-RNF-SEG-03-2 compra en 5 pantallas, celular, sin violaciones de CSP', async ({ browser, request }) => {
  const { andes, iniciaEn, ambito } = await datosDePrueba(request);
  const cliente = await clienteConPase(request, ambito, 'e2e-5pasos');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  const csp = await vigilarCsp(ctx, page);
  const vistas = registrarPantallas(page);

  const doc = await page.goto(`/pelicula/${andes}`);
  await (await horarioDeFuncion(page, iniciaEn)).click();

  await asiento(page, 'E', 1).click({ timeout: 15_000 });
  await expect(asiento(page, 'E', 1)).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: /apartar/i }).click();

  await expect(page).toHaveURL(/\/compra\/entradas/, { timeout: 15_000 });
  await page.getByRole('button', { name: /continuar|siguiente|ir a pagar|pagar/i }).first().click();

  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 15_000 });
  await page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first().click();
  await page.getByLabel(/celular/i).fill('987654321');
  await page.getByLabel(/c[oó]digo/i).fill('123456');
  await page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }).click();

  await expect(page).toHaveURL(/\/compra\/(?!entradas)[^/]+\/?$/, { timeout: 30_000 });
  await expect(page.getByText(/completada|tus entradas/i).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole('img', { name: /qr/i }).first()).toBeVisible();

  expect(vistas, `pantallas recorridas: ${vistas.join(' → ')}`).toEqual(PASOS.map(([n]) => n));
  const enPagina = await page.evaluate(() => (window as any).__csp ?? []);
  expect([...csp, ...enPagina], 'violaciones de CSP').toEqual([]);
  // Al final: la cabecera la pone el proxy completo (T-039); sin ella no hay CSP que violar.
  expect(doc?.headers()['content-security-policy'], 'la pagina debe llevar CSP (E10 §8)').toBeTruthy();
  await ctx.close();
});

// --- CA-RNF-USA-03-2: solo teclado ---------------------------------------------------
async function tabHasta(page: Page, objetivo: Locator, maximo = 80) {
  for (let i = 0; i < maximo; i++) {
    if (await objetivo.evaluate((el) => el === document.activeElement || el.contains(document.activeElement)).catch(() => false)) return;
    await page.keyboard.press('Tab');
  }
  throw new Error('no se llego al control con Tab');
}

test('CA-RNF-USA-03-2 la compra completa se hace solo con teclado', async ({ browser, request }) => {
  const { andes, iniciaEn, ambito } = await datosDePrueba(request);
  const cliente = await clienteConPase(request, ambito, 'e2e-teclado');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  await page.goto(`/pelicula/${andes}`);

  const elegir = await horarioDeFuncion(page, iniciaEn, true);
  await tabHasta(page, elegir);
  await page.keyboard.press('Enter');

  // Mapa: una sola parada de tabulacion; flechas hasta la fila E y Inicio.
  const grid = page.getByRole('grid');
  await expect(grid).toBeVisible({ timeout: 15_000 });
  await tabHasta(page, grid);
  for (let i = 0; i < 12; i++) {
    const nombre = await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent ?? '');
    if (/^Fila E,/.test(nombre)) break;
    await page.keyboard.press(/^Fila [F-J],/.test(nombre) ? 'ArrowUp' : 'ArrowDown');
  }
  await page.keyboard.press('Home');
  await expect(asiento(page, 'E', 1)).toBeFocused();
  await expect(asiento(page, 'E', 1)).toHaveAccessibleName(/^Fila E, asiento 1, libre, S\/ \d+\.\d{2}$/);
  await page.keyboard.press('Space');
  await expect(asiento(page, 'E', 1)).toHaveAttribute('aria-pressed', 'true');
  await tabHasta(page, page.getByRole('button', { name: /apartar/i }));
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/\/compra\/entradas/, { timeout: 15_000 });
  await tabHasta(page, page.getByRole('button', { name: /continuar|siguiente|ir a pagar|pagar/i }).first());
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 15_000 });
  await tabHasta(page, page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first());
  await page.keyboard.press('Space');
  await tabHasta(page, page.getByLabel(/celular/i));
  await page.keyboard.type('987654321');
  await tabHasta(page, page.getByLabel(/c[oó]digo/i));
  await page.keyboard.type('123456');
  await tabHasta(page, page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }));
  await page.keyboard.press('Enter');

  await expect(page).toHaveURL(/\/compra\/(?!entradas)[^/]+\/?$/, { timeout: 30_000 });
  await expect(page.getByText(/completada|tus entradas/i).first()).toBeVisible({ timeout: 30_000 });
  await ctx.close();
});

// --- CA-RF-SIS-03-4 ------------------------------------------------------------------
test('CA-RF-SIS-03-4 PASARELA_NO_DISPONIBLE muestra el mensaje de E12 §6 con la hora del apartado', async ({ browser, request }) => {
  const { fid, ambito } = await datosDePrueba(request);
  const cliente = await clienteConPase(request, ambito, 'e2e-pasarela');
  const mapa = await comoCliente(request, cliente, 'GET', `/funciones/${fid}/mapa`);
  const f1 = mapa.asientos.find((a: any) => a.etiqueta === 'F-1').id;
  const ap = await comoCliente(request, cliente, 'POST', '/apartados', { funcion_id: fid, asiento_ids: [f1] });
  const apartado = ap.apartado ?? ap;
  const cuerpo = await comoCliente(request, cliente, 'POST', '/compras', {
    apartado_id: apartado.id,
    items: [{ asiento_id: f1, tipo_entrada: 'adulto' }],
    comprobante: { tipo: 'boleta', dni: null },
    correo_entrega: null,
  });
  const compra = cuerpo.compra ?? cuerpo;

  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  // Se reemplaza la respuesta del pago (E07 §6.3, fila "Cortacircuitos abierto").
  await page.route(`**/api/v1/compras/${compra.id}/pagos`, (ruta) =>
    ruta.fulfill({
      status: 503,
      headers: { 'Content-Type': 'application/problem+json', 'Retry-After': '30' },
      body: JSON.stringify({
        type: 'https://kuntur.example/errores/PASARELA_NO_DISPONIBLE', title: 'Pasarela no disponible',
        status: 503, codigo: 'PASARELA_NO_DISPONIBLE', detalle: 'x', traza_id: '0'.repeat(32),
      }),
    }),
  );
  await page.goto(`/compra/${compra.id}/pago`);
  await page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first().click();
  await page.getByLabel(/celular/i).fill('987654321');
  await page.getByLabel(/c[oó]digo/i).fill('123456');
  await page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }).click();

  const vence = new Date(compra.vence_en ?? apartado.vence_en);
  const hora = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Lima', hour: 'numeric', minute: '2-digit', hour12: true })
    .format(vence).replace(/\s?[AP]M$/i, '');
  const aviso = page.getByText(/El sistema de pagos no responde/);
  await expect(aviso).toBeVisible({ timeout: 10_000 });
  await expect(aviso).toContainText(/siguen apartados hasta las/);
  await expect(aviso).toContainText(hora);
  await expect(aviso).toContainText(/Vuelve a intentar en unos segundos/);
  await ctx.close();
});

// --- CA-RF-CLI-12-1 ------------------------------------------------------------------
async function leerQr(objetivo: Locator): Promise<string | null> {
  const png = PNG.sync.read(await objetivo.screenshot());
  const r = jsQR(new Uint8ClampedArray(png.data), png.width, png.height);
  return r?.data ?? null;
}

test('CA-RF-CLI-12-1 mis entradas se ven sin conexion y el QR leido es el token_qr', async ({ browser, request }) => {
  const { fid, ambito } = await datosDePrueba(request);
  const cliente = await clienteConPase(request, ambito, 'e2e-offline');
  const hecha = await prueba<any>(request, 'POST', '/compras-completadas', { cuenta_id: cliente.cuentaId, funcion_id: fid, etiquetas: ['G-1'] });
  const compra = hecha.compra ?? hecha;
  const token: string = compra.entradas[0].token_qr;
  expect(token).toMatch(/^KC1\./);

  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  await page.goto('/');
  await page.evaluate(async () => { await navigator.serviceWorker?.ready; });
  // Otra navegacion, ya controlada por el service worker. `page.goto` y no `page.reload`:
  // con COOP (E10 §8), `page.reload` de Playwright 1.49 se cuelga en Firefox (duda 231).
  await page.goto('/');
  await page.getByRole('link', { name: /mis entradas/i }).first().click();
  await expect(page.getByText('G-1').first()).toBeVisible({ timeout: 15_000 });
  const rutaMisEntradas = new URL(page.url()).pathname;

  await ctx.setOffline(true);
  await page.goto(rutaMisEntradas).catch(() => {}); // sin red: la sirve el service worker
  await expect(page.getByText(/sin conexi[oó]n/i).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('G-1').first()).toBeVisible();

  let qr = page.getByRole('img', { name: /qr/i }).first();
  if (!(await qr.isVisible().catch(() => false))) {
    await page.getByText('G-1').first().click();
    qr = page.getByRole('img', { name: /qr/i }).first();
  }
  await expect(qr).toBeVisible({ timeout: 10_000 });
  expect(await leerQr(qr), 'el QR dibujado sin conexion debe decir el token_qr').toBe(token);
  await ctx.setOffline(false);
  await ctx.close();
});
