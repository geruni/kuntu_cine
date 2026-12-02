// Fase 8, T-057: accesibilidad automatica (E12 §5, V01 §9).
//
// CA-RNF-USA-03-1: `axe-core` en las 5 pantallas del flujo de compra y en la fila → 0
// violaciones serias o criticas. Ademas (E12 §5 "en cada pantalla"; lo pide la sesion de la
// fase 8): las demas pantallas de E12 §3 de las cuatro areas.
//
// CA-RNF-USA-03-2 (flujo completo solo con teclado y nombre accesible de cada asiento) ya esta
// escrita en `fase3-compra.spec.ts` y `fase2-asientos.spec.ts`; no se repite.
//
// Reglas: WCAG 2.0 y 2.1, niveles A y AA (`wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`). Se
// cuentan solo los impactos `serious` y `critical` (V02 CA-RNF-USA-03-1). Las de impacto menor
// se anotan en el informe de la prueba, sin fallar.
import { test, expect, type Page, type APIRequestContext, type TestInfo } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { API, prueba, reinicio, semilla } from './apoyo';
import { clienteConPase, entrarComo, sesionPersonal, como, type Sesion } from './apoyo-fase4';

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const ETIQUETAS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

type Hallazgo = { pantalla: string; regla: string; impacto: string; nodos: string[] };

/** Ejecuta axe en la pantalla actual. Devuelve las violaciones serias o criticas y deja todas
 *  (incluidas las menores) como adjunto del informe. */
async function auditar(page: Page, pantalla: string, info: TestInfo): Promise<Hallazgo[]> {
  // (Sin `networkidle`: las pantallas con sondeo o SSE nunca quedan "en reposo".)
  // Esperar a que la pantalla termine de cargar: sin esqueletos que "respiran" (E12 §3).
  await expect(page.locator('.esqueleto')).toHaveCount(0, { timeout: 15_000 }).catch(() => undefined);
  const r = await new AxeBuilder({ page }).withTags(ETIQUETAS).analyze();
  const todas = r.violations.map((v) => ({
    pantalla, regla: v.id, impacto: String(v.impact), nodos: v.nodes.slice(0, 5).map((n) => n.target.join(' ')),
  }));
  await info.attach(`axe-${pantalla}`, { body: JSON.stringify(todas, null, 2), contentType: 'application/json' });
  return todas.filter((h) => h.impacto === 'serious' || h.impacto === 'critical');
}

function resumen(h: Hallazgo[]): string {
  return h.map((x) => `[${x.pantalla}] ${x.regla} (${x.impacto}): ${x.nodos.join(' | ')}`).join('\n');
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
});

// --- CA-RNF-USA-03-1: las 5 pantallas del flujo -------------------------------------------------
test('CA-RNF-USA-03-1 axe en las 5 pantallas del flujo de compra: 0 violaciones serias o criticas', async ({ browser, request }, info) => {
  const s = await semilla(request);
  const fid = s.funcion('fn_normal');
  const detalle = await (await request.get(`${API}/funciones/${fid}`)).json();
  const cliente = await clienteConPase(request, fid, 'e2e-axe');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  const graves: Hallazgo[] = [];

  // Paso 1: funcion (ficha de la pelicula).
  await page.goto(`/pelicula/${s.pelicula('andes')}`);
  const sede = page.getByRole('combobox', { name: /sede/i });
  await expect(sede).toBeVisible({ timeout: 15_000 });
  await sede.selectOption({ label: 'Los Olivos' });
  const lima = new Date(new Date(detalle.inicia_en).toLocaleString('en-US', { timeZone: 'America/Lima' }));
  await page.getByRole('group', { name: /d[ií]a/i })
    .getByRole('button', { name: new RegExp(`\\b${lima.getDate()} ${MESES[lima.getMonth()]}$`) }).click();
  await page.getByRole('group', { name: /horario/i }).getByRole('button', { name: /^5:00 p\. m\..*Sala 1\b/ }).click();
  graves.push(...await auditar(page, '1-funcion', info));
  await page.getByRole('link', { name: /elegir asientos/i }).click();

  // Paso 2: asientos (con un asiento elegido, para auditar tambien ese estado).
  const e1 = page.getByRole('grid').getByRole('button', { name: /^Fila E, asiento 1,/ });
  await e1.click({ timeout: 15_000 });
  await expect(e1).toHaveAttribute('aria-pressed', 'true');
  graves.push(...await auditar(page, '2-asientos', info));
  await page.getByRole('button', { name: /apartar/i }).click();

  // Paso 3: entradas y comprobante (con "Necesito factura" abierto si existe).
  await expect(page).toHaveURL(/\/compra\/entradas/, { timeout: 15_000 });
  graves.push(...await auditar(page, '3-entradas', info));
  const factura = page.getByRole('checkbox', { name: /factura/i }).or(page.getByRole('radio', { name: /factura/i }));
  if (await factura.count()) {
    await factura.first().check();
    graves.push(...await auditar(page, '3-entradas-factura', info));
    const boleta = page.getByRole('radio', { name: /boleta/i });
    if (await boleta.count()) await boleta.first().check(); else await factura.first().uncheck();
  }
  await page.getByRole('button', { name: /continuar|siguiente|ir a pagar|pagar/i }).first().click();

  // Paso 4: pago.
  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 15_000 });
  await page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first().click();
  graves.push(...await auditar(page, '4-pago', info));
  await page.getByLabel(/celular/i).fill('987654321');
  await page.getByLabel(/c[oó]digo/i).fill('123456');
  await page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }).click();

  // Paso 5: confirmacion con QR.
  await expect(page).toHaveURL(/\/compra\/(?!entradas)[^/]+\/?$/, { timeout: 30_000 });
  await expect(page.getByRole('img', { name: /qr/i }).first()).toBeVisible({ timeout: 30_000 });
  graves.push(...await auditar(page, '5-confirmacion', info));

  expect(graves, resumen(graves)).toEqual([]);
  await ctx.close();
});

// --- CA-RNF-USA-03-1: la fila ------------------------------------------------------------------
async function preventaLenta(req: APIRequestContext) {
  const LIMA_MS = -5 * 3600_000;
  const l = new Date(Date.now() + LIMA_MS);
  const objetivo = Date.UTC(l.getUTCFullYear(), l.getUTCMonth(), l.getUTCDate() + 2, 12, 30);
  const segundos = Math.ceil((objetivo - Date.now()) / 1000) + 30;
  const fn = await prueba<any>(req, 'POST', '/funciones', {
    pelicula: 'robotito', sede_codigo: 'LOL', sala_numero: 6, inicia_en_seg: segundos, estado: 'programada',
    preventa: { inicia_en_seg: 0, ritmo_admision_por_min: 1, max_asientos_por_compra: 10, max_asientos_por_cuenta: 10 },
  });
  await expect.poll(async () => (await (await req.get(`${API}/filas/${fn.ambito_fila}/estado`)).json()).estado, { timeout: 15_000 })
    .toBe('abierta');
  return { fid: String(fn.funcion_id), ambito: String(fn.ambito_fila), dia: new Date(objetivo + LIMA_MS) };
}

test('CA-RNF-USA-03-1 axe en la sala de espera de la fila', async ({ browser, request }, info) => {
  const s = await semilla(request);
  const p = await preventaLenta(request);
  // Tres personas delante a 1 por minuto: quien entra queda esperando varios minutos.
  for (let i = 0; i < 3; i++) {
    const c = await clienteSinPase(request, `e2e-axe-delante-${i}`);
    expect((await como(request, c, 'POST', `/filas/${p.ambito}/turnos`)).estado).toBe(200);
  }
  const yo = await clienteSinPase(request, 'e2e-axe-fila');
  const ctx = await browser.newContext();
  await entrarComo(ctx, yo);
  const page = await ctx.newPage();
  await page.goto(`/pelicula/${s.pelicula('robotito')}`);
  await page.getByRole('combobox', { name: /sede/i }).selectOption({ label: 'Los Olivos' });
  await page.getByRole('group', { name: /d[ií]a/i })
    .getByRole('button', { name: new RegExp(`\\b${p.dia.getUTCDate()} ${MESES[p.dia.getUTCMonth()]}$`) }).click();
  await page.getByRole('group', { name: /horario/i }).getByRole('button', { name: /^7:30 a\. m\..*Sala 6\b/ }).click();
  await page.getByRole('link', { name: /elegir asientos/i }).click();
  await expect(page).toHaveURL(/\/fila\//, { timeout: 15_000 });
  await expect(page.getByText(/posici[oó]n[^0-9]*\d+/i).first()).toBeVisible({ timeout: 15_000 });
  const graves = await auditar(page, 'fila', info);
  expect(graves, resumen(graves)).toEqual([]);
  await ctx.close();
});

async function clienteSinPase(req: APIRequestContext, prefijo: string): Promise<Sesion> {
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const x = items[0];
  const limpiar = (v: string, n: string) => (v.startsWith(`${n}=`) ? v.slice(n.length + 1) : v).split(';')[0];
  return { cuentaId: x.cuenta_id, sesion: limpiar(x.cookie_sesion, 'kc_sesion'), csrf: limpiar(x.csrf ?? '', 'kc_csrf'), correo };
}

// --- E12 §3: el resto de las pantallas ------------------------------------------------------------
/** Pantallas del cliente a las que se llega por enlaces visibles (sin suponer rutas). */
test('E12 §5 axe en las demas pantallas del cliente', async ({ browser, request }, info) => {
  test.setTimeout(400_000);
  const s = await semilla(request);
  const fid = s.funcion('fn_normal');
  const cliente = await clienteConPase(request, fid, 'e2e-axe-cli');
  // Una compra hecha, para que "Mis entradas" y "Mis compras" no esten vacias.
  await prueba(request, 'POST', '/compras-completadas', { cuenta_id: cliente.cuentaId, funcion_id: fid, etiquetas: ['G-1', 'G-2'] });
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();
  const graves: Hallazgo[] = [];

  await page.goto('/');
  graves.push(...await auditar(page, 'cartelera', info));
  const visitar = async (nombre: RegExp, pantalla: string, dentro?: ReturnType<Page['getByRole']>) => {
    await page.goto('/');
    const enlace = (dentro ?? page).getByRole('link', { name: nombre }).first();
    // `count()` no espera: primero dejar que el encabezado y el pie se dibujen.
    const hay = await enlace.waitFor({ state: 'visible', timeout: 15_000 }).then(() => true, () => false);
    if (!hay) { graves.push({ pantalla, regla: 'sin-enlace', impacto: 'serious', nodos: [String(nombre)] }); return; }
    await enlace.click();
    await expect(page.getByRole('main')).toBeVisible({ timeout: 15_000 }).catch(() => undefined);
    graves.push(...await auditar(page, pantalla, info));
  };
  await visitar(/mis entradas/i, 'mis-entradas');
  // "Mis compras" no esta en el encabezado: se llega desde "Mis entradas" (donde quedo la pagina).
  const compras = page.locator('main a[href$="compras"]').first();
  if (await compras.waitFor({ timeout: 15_000 }).then(() => true, () => false)) {
    await compras.click();
    graves.push(...await auditar(page, 'mis-compras', info));
  } else graves.push({ pantalla: 'mis-compras', regla: 'sin-enlace', impacto: 'serious', nodos: ['main a[href$="compras"]'] });
  await visitar(/notificaciones/i, 'notificaciones');
  await visitar(/hola,|mi cuenta/i, 'mi-cuenta');
  const pie = page.getByRole('contentinfo');
  await visitar(/libro de reclamaciones/i, 'libro-de-reclamaciones', pie);
  await visitar(/t[eé]rminos/i, 'terminos', pie);
  await visitar(/pol[ií]tica de privacidad|privacidad/i, 'privacidad', pie);
  await visitar(/cancelaci[oó]n/i, 'politica-de-cancelacion', pie);
  await page.goto(`/pelicula/${s.pelicula('andes')}`);
  graves.push(...await auditar(page, 'ficha-de-pelicula', info));

  // Sin sesion: ingresar y registrarse.
  const anon = await browser.newContext();
  const pa = await anon.newPage();
  await pa.goto('/');
  const ingresar = pa.getByRole('link', { name: /ingresar|iniciar sesi[oó]n/i }).first();
  if (await ingresar.count()) {
    await ingresar.click();
    graves.push(...await auditar(pa, 'ingresar', info));
  }
  await anon.close();

  expect(graves, resumen(graves)).toEqual([]);
  await ctx.close();
});

const PERSONAL: [string, string][] = [
  ['cajero.lol@prueba.kuntur', '/taquilla'],
  ['ingreso.lol@prueba.kuntur', '/puerta'],
  ['supervisor.lol@prueba.kuntur', '/gestion'],
  ['operaciones.lol@prueba.kuntur', '/gestion'],
  ['gerente1@prueba.kuntur', '/gestion'],
  ['finanzas@prueba.kuntur', '/gestion'],
  ['admin@prueba.kuntur', '/gestion'],
];

for (const [correo, inicio] of PERSONAL) {
  test(`E12 §5 axe en las pantallas de ${correo.split('@')[0]} (${inicio})`, async ({ browser, request }, info) => {
    test.setTimeout(900_000);
    const s = await sesionPersonal(request, correo);
    const ctx = await browser.newContext();
    await entrarComo(ctx, s);
    const page = await ctx.newPage();
    const graves: Hallazgo[] = [];
    await page.goto(inicio);
    await expect(page.getByRole('main')).toBeVisible({ timeout: 15_000 }).catch(() => undefined);
    graves.push(...await auditar(page, `${inicio}-portada`, info));
    // Cada enlace interno de la navegacion del area (indice lateral de gestion, menus de
    // taquilla y puerta): se visita y se audita.
    const hrefs = await page.locator('nav a[href^="/"]').evaluateAll((as) =>
      [...new Set(as.map((a) => (a as HTMLAnchorElement).getAttribute('href') ?? ''))]);
    // Sin enlaces que cierran la sesion o descargan archivos (CSV de reportes).
    const propios = hrefs.filter((h) => h.startsWith(inicio) && h !== inicio && !/salir|cerrar|\.csv/i.test(h)).slice(0, 25);
    for (const h of propios) {
      await page.goto(h);
      await expect(page.getByRole('main')).toBeVisible({ timeout: 15_000 }).catch(() => undefined);
      graves.push(...await auditar(page, h, info));
    }
    expect(graves, resumen(graves)).toEqual([]);
    await ctx.close();
  });
}
