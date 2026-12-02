// Recorrido con teclado (T-057, CA-RNF-USA-03-2, E12 §5 2.1.1, 2.4.3, 2.4.7). Evidencia, no prueba
// del repositorio: lo corre quien quiera repetir docs/evidencias/accesibilidad/teclado.md. Ver
// guiones/LEEME.md para correrlo. Reinicia la base de prueba (escenario base) al empezar.
import { test, expect, type Page, type Locator, type APIRequestContext } from '@playwright/test';
import * as fs from 'node:fs';
import { API, prueba, semilla, reinicio } from '../../../../pruebas/e2e/pruebas/apoyo';
import { clienteConPase, entrarComo, como, type Sesion } from '../../../../pruebas/e2e/pruebas/apoyo-fase4';

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const SALIDA = process.env.KC_SALIDA ?? '/tmp/teclado.json';
type Parada = { n: number; quien: string; contorno: string; visible: boolean };
type Informe = { pantalla: string; paradas: Parada[]; problemas: string[]; notas: string[] };
const informes: Informe[] = [];

async function parada(page: Page): Promise<{ quien: string; contorno: string; okContorno: boolean; visible: boolean; clave: string }> {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (!el || el === document.body) return { quien: '(body)', contorno: '-', okContorno: false, visible: false, clave: 'body' };
    const rol = el.getAttribute('role') ?? (el.tagName === 'A' ? 'enlace' : el.tagName === 'BUTTON' ? 'boton' : el.tagName.toLowerCase());
    const tipo = el instanceof HTMLInputElement ? `[${el.type}]` : '';
    let nombre = el.getAttribute('aria-label') ?? (el.id ? document.querySelector(`label[for="${el.id}"]`)?.textContent : null) ?? el.textContent ?? '';
    if (!nombre && el instanceof HTMLInputElement) nombre = el.closest('label')?.textContent ?? el.placeholder ?? '';
    nombre = nombre.replace(/\s+/g, ' ').trim().slice(0, 60);
    // El contorno puede estar en el control o en su contenedor (:focus-within, p. ej. el buscador).
    let okContorno = false; let contorno = 'ninguno';
    for (let x: HTMLElement | null = el, i = 0; x && i < 3; x = x.parentElement, i++) {
      const c = getComputedStyle(x);
      const w = parseFloat(c.outlineWidth);
      if (c.outlineStyle !== 'none' && w >= 2) { okContorno = true; contorno = `${w}px ${c.outlineStyle}${i ? ' (contenedor)' : ''}`; break; }
    }
    const r = el.getBoundingClientRect();
    const visible = r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
    const clave = `${el.tagName}#${el.id}|${nombre}|${Math.round(r.top + scrollY)}|${Math.round(r.left)}`;
    return { quien: `${rol}${tipo} «${nombre}»`, contorno, okContorno, visible, clave };
  });
}

async function desdeElInicio(page: Page) {
  // Punto de partida de la navegación secuencial al principio del documento (como al cargar).
  await page.evaluate(() => { const b = document.body; b.tabIndex = -1; b.focus(); b.removeAttribute('tabindex'); window.scrollTo(0, 0); });
}

/** Tabula desde el principio hasta volver al inicio de la página o `max` paradas. */
async function recorrer(page: Page, pantalla: string, max = 120): Promise<Informe> {
  const inf: Informe = { pantalla, paradas: [], problemas: [], notas: [] };
  await desdeElInicio(page);
  await page.keyboard.press('Tab');
  const vistas = new Set<string>();
  let primera = '';
  for (let i = 1; i <= max; i++) {
    const p = await parada(page);
    if (i === 1) primera = p.clave;
    else if (p.clave === primera || p.clave === 'body') { inf.notas.push(`vuelve al inicio tras ${i - 1} paradas (sin trampa)`); break; }
    if (vistas.has(p.clave)) { inf.problemas.push(`parada repetida (posible trampa): ${p.quien}`); break; }
    vistas.add(p.clave);
    inf.paradas.push({ n: i, quien: p.quien, contorno: p.contorno, visible: p.visible });
    if (!p.okContorno) inf.problemas.push(`sin contorno de 2 px: ${p.quien}`);
    if (!p.visible) inf.problemas.push(`fuera de la vista al enfocar: ${p.quien}`);
    if (i === max) inf.problemas.push(`más de ${max} paradas sin volver al inicio`);
    await page.keyboard.press('Tab');
  }
  informes.push(inf);
  return inf;
}

async function tabHasta(page: Page, objetivo: Locator, maximo = 100) {
  for (let i = 0; i < maximo; i++) {
    if (await objetivo.evaluate((el) => el === document.activeElement || el.contains(document.activeElement)).catch(() => false)) return;
    await page.keyboard.press('Tab');
  }
  throw new Error('no se llego al control con Tab');
}

async function focoEnTitulo(page: Page, inf: Informe) {
  await page.waitForTimeout(400);
  const tag = await page.evaluate(() => `${document.activeElement?.tagName}: ${document.activeElement?.textContent?.trim().slice(0, 50)}`);
  inf.notas.push(`al llegar, el foco está en ${tag}`);
  if (!/^H1/.test(tag)) inf.problemas.push(`al cambiar de paso el foco no va al encabezado (${tag})`);
}

test.beforeAll(async ({ request }) => { await reinicio(request, 'base'); });
test.afterAll(() => { fs.writeFileSync(SALIDA, JSON.stringify(informes, null, 2)); });

test('compra completa con teclado, pantalla por pantalla', async ({ browser, request }) => {
  test.setTimeout(300_000);
  const s = await semilla(request);
  const fid = s.funcion('fn_normal');
  const detalle = await (await request.get(`${API}/funciones/${fid}`)).json();
  const cliente = await clienteConPase(request, fid, 'kb');
  const ctx = await browser.newContext();
  await entrarComo(ctx, cliente);
  const page = await ctx.newPage();

  // Cartelera: el primer Tab es "Saltar al contenido", visible, y lleva al contenido.
  await page.goto('/');
  await page.getByRole('main').waitFor();
  await page.waitForTimeout(800);
  const llegada = await page.evaluate(() => `${document.activeElement?.tagName}`);
  await desdeElInicio(page);
  const salto: Informe = { pantalla: 'saltar al contenido', paradas: [], problemas: [], notas: [] };
  await page.keyboard.press('Tab');
  const p1 = await parada(page);
  salto.notas.push(`primer Tab: ${p1.quien}, visible=${p1.visible}, contorno=${p1.contorno}`);
  if (!/Saltar al contenido/.test(p1.quien) || !p1.visible) salto.problemas.push('el primer Tab no muestra "Saltar al contenido"');
  await page.keyboard.press('Enter');
  const destino = await page.evaluate(() => document.activeElement?.id ?? document.activeElement?.tagName);
  salto.notas.push(`Enter lleva el foco a: ${destino}`);
  if (destino !== 'principal') salto.problemas.push(`Enter no mueve el foco al contenido (${destino})`);
  await page.keyboard.press('Tab');
  salto.notas.push(`el siguiente Tab cae en: ${(await parada(page)).quien}`);
  salto.notas.push(`al cargar la cartelera el foco está en ${llegada}`);
  informes.push(salto);

  await recorrer(page, 'cartelera');

  // Paso 1: ficha, todo con teclado.
  await page.goto(`/pelicula/${s.pelicula('andes')}`);
  const sede = page.getByRole('combobox', { name: /sede/i });
  await expect(sede).toBeVisible({ timeout: 15_000 });
  await tabHasta(page, sede);
  await sede.selectOption({ label: 'Los Olivos' });
  const lima = new Date(new Date(detalle.inicia_en).toLocaleString('en-US', { timeZone: 'America/Lima' }));
  await tabHasta(page, page.getByRole('group', { name: /d[ií]a/i }).getByRole('button', { name: new RegExp(`\\b${lima.getDate()} ${MESES[lima.getMonth()]}$`) }));
  await page.keyboard.press('Enter');
  const horario = page.getByRole('group', { name: /horario/i }).getByRole('button', { name: /^5:00 p\. m\..*Sala 1\b/ });
  await tabHasta(page, horario);
  await page.keyboard.press('Enter');
  const elegir = page.getByRole('link', { name: /elegir asientos/i });
  await expect(elegir).toBeVisible();
  await recorrer(page, '1 · función (ficha)');
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await tabHasta(page, elegir);
  await page.keyboard.press('Enter');

  // Paso 2: mapa.
  const grid = page.getByRole('grid');
  await expect(grid).toBeVisible({ timeout: 15_000 });
  const llegada2: Informe = { pantalla: '2 · asientos (llegada)', paradas: [], problemas: [], notas: [] };
  await focoEnTitulo(page, llegada2); informes.push(llegada2);
  const inf2 = await recorrer(page, '2 · asientos');
  const paradasMapa = inf2.paradas.filter((p) => /Fila [A-Z], asiento/.test(p.quien)).length;
  inf2.notas.push(`paradas de Tab dentro del mapa: ${paradasMapa} (E12 §4: una sola)`);
  if (paradasMapa !== 1) inf2.problemas.push(`el mapa tiene ${paradasMapa} paradas de Tab`);
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await tabHasta(page, grid);
  for (let i = 0; i < 12; i++) {
    const nombre = await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? '');
    if (/^Fila E,/.test(nombre)) break;
    await page.keyboard.press(/^Fila [F-J],/.test(nombre) ? 'ArrowUp' : 'ArrowDown');
  }
  await page.keyboard.press('Home');
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('End');
  const fin = await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? '');
  inf2.notas.push(`Inicio, → y Fin en la fila E: el foco termina en «${fin}»`);
  await page.keyboard.press('Home');
  await page.keyboard.press('Space');
  const anuncio = await page.locator('[aria-live]').allTextContents();
  inf2.notas.push(`Espacio elige el asiento; región en vivo: «${anuncio.join(' ').replace(/\s+/g, ' ').trim().slice(0, 80)}»`);
  await expect(page.getByRole('grid').getByRole('button', { name: /^Fila E, asiento 1,/ })).toHaveAttribute('aria-pressed', 'true');
  await tabHasta(page, page.getByRole('button', { name: /apartar/i }));
  await page.keyboard.press('Enter');

  // Paso 3.
  await expect(page).toHaveURL(/\/compra\/entradas/, { timeout: 15_000 });
  const inf3: Informe = { pantalla: '3 · entradas (llegada)', paradas: [], problemas: [], notas: [] };
  await focoEnTitulo(page, inf3); informes.push(inf3);
  await recorrer(page, '3 · entradas y comprobante');
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await tabHasta(page, page.getByRole('button', { name: /continuar|siguiente|ir a pagar|pagar/i }).first());
  await page.keyboard.press('Enter');

  // Paso 4.
  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 15_000 });
  const inf4: Informe = { pantalla: '4 · pago (llegada)', paradas: [], problemas: [], notas: [] };
  await focoEnTitulo(page, inf4); informes.push(inf4);
  await tabHasta(page, page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first());
  await page.keyboard.press('Space');
  await recorrer(page, '4 · pago (Yape elegido)');
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  // Pagar sin datos: el error debe quedar a la vista y anunciado.
  await tabHasta(page, page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }));
  await page.keyboard.press('Enter');
  await page.waitForTimeout(500);
  const errPago = await page.evaluate(() => ({ foco: `${document.activeElement?.tagName} ${document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent?.slice(0, 40)}`, alertas: [...document.querySelectorAll('[role=alert]')].map((a) => a.textContent?.trim().slice(0, 80)) }));
  inf4.notas.push(`pagar sin datos: foco en ${errPago.foco}; role=alert: ${JSON.stringify(errPago.alertas)}`);
  await tabHasta(page, page.getByLabel(/celular/i));
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('987654321');
  await tabHasta(page, page.getByLabel(/c[oó]digo/i));
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('123456');
  await tabHasta(page, page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }));
  await page.keyboard.press('Enter');

  // Paso 5.
  await expect(page).toHaveURL(/\/compra\/(?!entradas)[^/]+\/?$/, { timeout: 30_000 });
  await expect(page.getByRole('img', { name: /qr/i }).first()).toBeVisible({ timeout: 30_000 });
  const inf5: Informe = { pantalla: '5 · confirmación (llegada)', paradas: [], problemas: [], notas: [] };
  await focoEnTitulo(page, inf5); informes.push(inf5);
  await recorrer(page, '5 · confirmación');

  // Mis entradas, mis compras y Libro de Reclamaciones.
  await page.goto('/entradas'); await page.getByRole('main').waitFor(); await page.waitForTimeout(1500);
  await recorrer(page, 'mis entradas');
  const compras = page.locator('main a[href$="compras"]').first();
  if (await compras.count()) { await compras.click(); await page.waitForTimeout(1500); await recorrer(page, 'mis compras'); }
  await page.goto('/libro-reclamaciones'); await page.getByRole('main').waitFor(); await page.waitForTimeout(1500);
  const libro = await recorrer(page, 'Libro de Reclamaciones');
  // Enviar la hoja vacía: el resumen de errores recibe el foco y enlaza cada campo.
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  const enviar = page.getByRole('button', { name: /enviar|presentar|registrar/i }).first();
  await tabHasta(page, enviar, 150);
  await page.keyboard.press('Enter');
  await page.waitForTimeout(600);
  const tras = await parada(page);
  libro.notas.push(`enviar vacío: el foco va a ${tras.quien}`);
  const enlaces = await page.locator('.resumen-errores a, [role=alert] a').count().catch(() => 0);
  libro.notas.push(`enlaces del resumen a los campos: ${enlaces}`);
  if (enlaces) {
    await tabHasta(page, page.locator('.resumen-errores a, [role=alert] a').first(), 10);
    await page.keyboard.press('Enter');
    await page.waitForTimeout(300);
    libro.notas.push(`Enter en el primer enlace lleva a: ${(await parada(page)).quien}`);
  }
  await ctx.close();
});

async function clienteSinPase(req: APIRequestContext, prefijo: string): Promise<Sesion> {
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const x = items[0];
  const limpiar = (v: string, n: string) => (v.startsWith(`${n}=`) ? v.slice(n.length + 1) : v).split(';')[0];
  return { cuentaId: x.cuenta_id, sesion: limpiar(x.cookie_sesion, 'kc_sesion'), csrf: limpiar(x.csrf ?? '', 'kc_csrf'), correo };
}

test('sala de espera con teclado', async ({ browser, request }) => {
  const s = await semilla(request);
  const LIMA_MS = -5 * 3600_000;
  const l = new Date(Date.now() + LIMA_MS);
  const objetivo = Date.UTC(l.getUTCFullYear(), l.getUTCMonth(), l.getUTCDate() + 2, 12, 30);
  const segundos = Math.ceil((objetivo - Date.now()) / 1000) + 30;
  const fn = await prueba<any>(request, 'POST', '/funciones', {
    pelicula: 'robotito', sede_codigo: 'LOL', sala_numero: 6, inicia_en_seg: segundos, estado: 'programada',
    preventa: { inicia_en_seg: 0, ritmo_admision_por_min: 1, max_asientos_por_compra: 10, max_asientos_por_cuenta: 10 },
  });
  const ambito = String(fn.ambito_fila);
  await expect.poll(async () => (await (await request.get(`${API}/filas/${ambito}/estado`)).json()).estado, { timeout: 15_000 }).toBe('abierta');
  for (let i = 0; i < 3; i++) await como(request, await clienteSinPase(request, `kb-delante-${i}`), 'POST', `/filas/${ambito}/turnos`);
  const yo = await clienteSinPase(request, 'kb-fila');
  const ctx = await browser.newContext();
  await entrarComo(ctx, yo);
  const page = await ctx.newPage();
  const dia = new Date(objetivo + LIMA_MS);
  await page.goto(`/pelicula/${s.pelicula('robotito')}`);
  await page.getByRole('combobox', { name: /sede/i }).selectOption({ label: 'Los Olivos' });
  await page.getByRole('group', { name: /d[ií]a/i }).getByRole('button', { name: new RegExp(`\\b${dia.getUTCDate()} ${MESES[dia.getUTCMonth()]}$`) }).click();
  await page.getByRole('group', { name: /horario/i }).getByRole('button', { name: /^7:30 a\. m\..*Sala 6\b/ }).click();
  const elegir = page.getByRole('link', { name: /elegir asientos/i });
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await tabHasta(page, elegir);
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/fila\//, { timeout: 15_000 });
  await expect(page.getByText(/posici[oó]n[^0-9]*\d+/i).first()).toBeVisible({ timeout: 15_000 });
  const inf: Informe = { pantalla: 'fila (llegada)', paradas: [], problemas: [], notas: [] };
  await focoEnTitulo(page, inf); informes.push(inf);
  const vivas = await page.locator('[aria-live], [role=status], [role=timer]').evaluateAll((xs) => xs.map((x) => `${x.getAttribute('role') ?? ''}/${x.getAttribute('aria-live') ?? ''}: ${x.textContent?.replace(/\s+/g, ' ').trim().slice(0, 60)}`));
  inf.notas.push(`regiones que anuncian: ${JSON.stringify(vivas)}`);
  await recorrer(page, 'fila (sala de espera)');
  await ctx.close();
});
