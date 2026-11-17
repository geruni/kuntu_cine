// Fase 6, T-044 (E12 §3): reventa completa entre dos clientes; cancelar una compra; elegir
// reembolso o cambio tras una funcion cancelada.
//
// Hoy (sin T-044) estas pantallas no existen. Nombres leidos del arbol accesible de las
// pantallas que ya existen (2026-11-16, sin abrir web/src): "Mis entradas" (/entradas) con
// un `article` "<pelicula> · Asiento A-1" por entrada y su `img` "Codigo QR de la entrada…";
// el enlace "Historial de compras" (/compras), donde cada compra es un enlace con su codigo
// KC-… hacia /compra/<id>; el pago con Yape en /compra/<id>/pago; el mapa con "Fila X,
// asiento N, …". Para lo nuevo, supuestos a partir de E12 §3 (duda 83):
//   - el `article` de una entrada vigente tiene un control /revender|vender|reventa/, que
//     abre un campo /precio/ y un boton /publicar/;
//   - el mapa de la funcion (/funcion/<id>/asientos) enlaza las ofertas de reventa
//     (/reventa/), y cada oferta tiene un boton /comprar/ que lleva al pago;
//   - el detalle de una compra (/compra/<id>) tiene /cancelar/ con una confirmacion, y tras
//     una funcion cancelada ofrece /reembolso/ y /cambio|cambiar/ (con el mapa de la destino).
// Se verifican los estados por la API (V03 §1), no solo por el texto en pantalla.
// Escritas para los tres motores: sin `page.reload` (duda 231) y sin `isVisible` como espera.
import { test, expect, type Page, type BrowserContext, type APIRequestContext } from '@playwright/test';
import { prueba, reinicio, semilla } from './apoyo';
import { clienteConPase, como, entrarComo, sesionPersonal, type Sesion } from './apoyo-fase4';

async function comprarPorApi(req: APIRequestContext, s: Sesion, fid: string, etiquetas: string[]) {
  const hecha = await prueba<any>(req, 'POST', '/compras-completadas', { cuenta_id: s.cuentaId, funcion_id: fid, etiquetas });
  const compra = hecha.compra ?? hecha;
  expect(compra.estado).toBe('completada');
  return compra;
}

async function abrir(ctx: BrowserContext, s: Sesion, ruta = '/'): Promise<Page> {
  await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await page.goto(ruta);
  return page;
}

async function irAMisEntradas(page: Page) {
  const enlace = page.getByRole('link', { name: /mis entradas/i }).first();
  await expect(enlace).toBeVisible({ timeout: 15_000 });
  await enlace.click();
}

/** La tarjeta de una entrada: `article` "<pelicula> · Asiento A-1" (sin confundir A-1 con A-15). */
function entradaDe(page: Page, etiqueta: string) {
  return page.getByRole('article', { name: new RegExp(`Asiento ${etiqueta}$`) }).first();
}

/** Una oferta en la lista de reventas de la funcion (forma aun no fijada: fila, elemento o tarjeta). */
function ofertaDe(page: Page, etiqueta: string) {
  const re = new RegExp(`\\b${etiqueta}(?!\\d)`);
  return page.getByRole('listitem').filter({ hasText: re })
    .or(page.getByRole('article').filter({ hasText: re }))
    .or(page.getByRole('row').filter({ hasText: re })).first();
}

/** "Mis entradas" → "Historial de compras" → la compra con ese codigo (/compra/<id>). */
async function irACompra(page: Page, codigo: string) {
  await irAMisEntradas(page);
  await page.getByRole('link', { name: /historial de compras/i }).first().click();
  const enlace = page.getByRole('link', { name: new RegExp(codigo) });
  await expect(enlace).toBeVisible({ timeout: 15_000 });
  await enlace.click();
  await expect(page).toHaveURL(/\/compra\/[^/]+\/?$/);
}

async function pagarConYapeEnPantalla(page: Page) {
  await expect(page).toHaveURL(/\/compra\/[^/]+\/pago/, { timeout: 15_000 });
  await page.getByRole('radio', { name: /yape/i }).or(page.getByRole('button', { name: /^yape$/i })).first().click();
  await page.getByLabel(/celular/i).fill('987654321');
  await page.getByLabel(/c[oó]digo/i).fill('123456');
  await page.getByRole('button', { name: /pagar s\/ \d+\.\d{2}/i }).click();
}

let fid = '';
let segunda = '';
let inicioSegunda = '';

/** Nombre del chip de un dia en hora de Lima, como "jue 19 nov" (duda 292). */
function diaCorto(iso: string): RegExp {
  const partes = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', weekday: 'short', day: 'numeric', month: 'short' })
    .formatToParts(new Date(iso));
  const de = (t: string) => (partes.find((p) => p.type === t)?.value ?? '').replace('.', '').toLowerCase();
  return new RegExp(`^${de('weekday').slice(0, 3)}\\.?\\s+${de('day')}\\s+${de('month').slice(0, 3)}`, 'i');
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
  const s = await semilla(request);
  fid = s.funcion('fn_normal');
  segunda = s.funcion('fn_segunda');
  const det = await request.get(`/api/v1/funciones/${segunda}`);
  inicioSegunda = (await det.json()).inicia_en;
});

test('T-044 reventa completa entre dos clientes', async ({ browser, request }) => {
  const vendedor = await clienteConPase(request, fid, 'e2e-vende');
  const original = (await comprarPorApi(request, vendedor, fid, ['A-1'])).entradas[0];

  // El vendedor publica desde "Mis entradas".
  const ctxV = await browser.newContext();
  const pv = await abrir(ctxV, vendedor);
  await irAMisEntradas(pv);
  const entrada = entradaDe(pv, 'A-1');
  await expect(entrada).toBeVisible({ timeout: 15_000 });
  await entrada.getByRole('button', { name: /revender|vender|reventa/i })
    .or(entrada.getByRole('link', { name: /revender|vender|reventa/i })).first().click();
  const precio = pv.getByLabel(/precio/i).first();
  await expect(precio).toBeVisible({ timeout: 10_000 });
  await precio.fill('18.00');
  await expect(pv.getByText(/1\.80/).first()).toBeVisible(); // comision de E02 §10 antes de publicar
  await pv.getByRole('button', { name: /publicar/i }).click();
  // Duda 293: un texto como "publicada" puede estar en pantalla antes de la respuesta;
  // se espera el estado en la API.
  await expect.poll(async () => {
    const mias = await como(request, vendedor, 'GET', '/yo/reventas');
    return (mias.cuerpo?.items as any[] ?? []).find((o) => String(o.entrada_id) === String(original.id))?.estado;
  }, { timeout: 15_000 }).toBe('publicada');
  await expect(pv.getByText(/publicada|en reventa/i).first()).toBeVisible({ timeout: 15_000 });

  // El comprador la ve en las ofertas de la funcion, la compra y recibe su QR.
  const comprador = await clienteConPase(request, fid, 'e2e-compra');
  const ctxC = await browser.newContext();
  const pc = await abrir(ctxC, comprador, `/funcion/${fid}/asientos`);
  const ofertas = pc.getByRole('link', { name: /reventa/i }).or(pc.getByRole('button', { name: /reventa/i })).first();
  await expect(ofertas).toBeVisible({ timeout: 15_000 });
  await ofertas.click();
  const fila = ofertaDe(pc, 'A-1');
  await expect(fila).toBeVisible({ timeout: 15_000 });
  await expect(fila).toContainText('18.00');
  await fila.getByRole('button', { name: /comprar/i }).click();
  await pagarConYapeEnPantalla(pc);
  await expect(pc.getByText(/completada|tus entradas/i).first()).toBeVisible({ timeout: 30_000 });
  await expect(pc.getByRole('img', { name: /qr/i }).first()).toBeVisible();

  const suyas = await como(request, comprador, 'GET', '/yo/entradas?estado=vigente');
  expect((suyas.cuerpo.items as any[]).map((e) => e.asiento_etiqueta), suyas.texto).toContain('A-1');

  // El vendedor ya no tiene la entrada vigente (E09 §11.3) ni ve su QR.
  const delVendedor = await como(request, vendedor, 'GET', '/yo/entradas?estado=vigente');
  expect((delVendedor.cuerpo.items as any[]).map((e) => String(e.id)), delVendedor.texto).not.toContain(String(original.id));
  await pv.goto('/');
  await irAMisEntradas(pv);
  await expect(pv.getByRole('heading', { name: /mis entradas/i })).toBeVisible({ timeout: 15_000 });
  await expect(pv.getByRole('img', { name: /qr.*asiento A-1$/i })).toHaveCount(0);
  await ctxV.close();
  await ctxC.close();
});

test('T-044 cancelar una compra desde "Mis compras" (RN-27)', async ({ browser, request }) => {
  const cliente = await clienteConPase(request, fid, 'e2e-cancela');
  const compra = await comprarPorApi(request, cliente, fid, ['B-1']);
  const ctx = await browser.newContext();
  const page = await abrir(ctx, cliente);
  await irACompra(page, compra.codigo);
  await page.getByRole('button', { name: /cancelar/i }).or(page.getByRole('link', { name: /cancelar/i })).first().click();
  // Confirmacion (E12 §3 "Cancelar compra"): dice cuanto se devuelve antes de confirmar.
  await expect(page.getByText(new RegExp(compra.total.replace('.', '\\.'))).first()).toBeVisible({ timeout: 10_000 });
  await page.getByRole('button', { name: /confirmar|s[ií], cancelar|cancelar compra/i }).last().click();
  // Duda 293: el estado se espera en la API (la entrada anulada y el reembolso), no por un
  // texto que podria estar antes de la respuesta. `GET /compras/{id}` no es atomico durante
  // el COMMIT: se consulta hasta ver las dos partes.
  let texto = '';
  await expect.poll(async () => {
    const despues = await como(request, cliente, 'GET', `/compras/${compra.id}`);
    texto = despues.texto;
    const c = despues.cuerpo?.compra ?? despues.cuerpo;
    const anuladas = (c?.entradas ?? []).every((e: any) => e.estado === 'anulada');
    const motivos = (c?.reembolsos ?? []).map((r: any) => r.motivo);
    return anuladas && motivos.includes('cancelacion_cliente');
  }, { timeout: 15_000, message: texto }).toBe(true);
  await expect(page.getByText(/reembolso|devolveremos|cancelada/i).first()).toBeVisible({ timeout: 15_000 });
  await ctx.close();
});

test('T-044 funcion cancelada: un comprador elige reembolso y otro cambio', async ({ browser, request }) => {
  // Una funcion propia de `andes` (la de fn_segunda), lejos de la cartelera (V03 §2).
  const propia = await prueba<any>(request, 'POST', '/funciones', {
    pelicula: 'andes', sede_codigo: 'LOL', sala_numero: 6, inicia_en_seg: 33 * 86400 + 3600, estado: 'en_venta',
  });
  const cancelar = String(propia.funcion_id);
  const uno = await clienteConPase(request, cancelar, 'e2e-elige-reemb');
  const dos = await clienteConPase(request, cancelar, 'e2e-elige-cambio');
  const c1 = await comprarPorApi(request, uno, cancelar, ['A-1']);
  const c2 = await comprarPorApi(request, dos, cancelar, ['B-1']);
  const ope = await sesionPersonal(request, 'operaciones.lol@prueba.kuntur');
  const r = await como(request, ope, 'POST', `/admin/funciones/${cancelar}/cancelacion`, { motivo: 'Falla del proyector de la sala' });
  expect(r.estado, r.texto).toBe(202);
  await expect.poll(async () => (await como(request, dos, 'GET', '/yo/opciones-cancelacion')).cuerpo?.items?.length ?? 0,
    { timeout: 30_000 }).toBeGreaterThan(0);

  // Reembolso.
  const ctx1 = await browser.newContext();
  const p1 = await abrir(ctx1, uno);
  await irACompra(p1, c1.codigo);
  await p1.getByRole('button', { name: /reembolso/i }).first().click();
  const confirmar = p1.getByRole('dialog').getByRole('button', { name: /confirmar|reembolso/i });
  if (await confirmar.count()) await confirmar.first().click(); // confirmacion opcional
  await expect(p1.getByText(/reembolso/i).first()).toBeVisible({ timeout: 15_000 });
  await expect.poll(async () => {
    const o = (await como(request, uno, 'GET', '/yo/opciones-cancelacion')).cuerpo.items.find((x: any) => String(x.compra_id) === String(c1.id));
    return o?.estado;
  }, { timeout: 15_000 }).toBe('reembolso_elegido');

  // Cambio a fn_segunda, con el mapa de la funcion destino.
  const ctx2 = await browser.newContext();
  const p2 = await abrir(ctx2, dos);
  await irACompra(p2, c2.codigo);
  await p2.getByRole('button', { name: /cambio|cambiar/i }).first().click();
  // Duda 292: hay varias funciones de `andes` a las 5:00 p. m. en una Sala 2. Se elige como
  // en el paso 1 de E12 §2: la sede (por omision, la de la funcion cancelada: LOL, la de
  // fn_segunda), el dia de fn_segunda y luego el horario.
  const dia = await p2.getByRole('group', { name: /^d[ií]a$/i }).getByRole('button', { name: diaCorto(inicioSegunda) })
    .or(p2.getByRole('group', { name: /^d[ií]a$/i }).getByRole('radio', { name: diaCorto(inicioSegunda) })).first();
  await dia.click({ timeout: 15_000 });
  await p2.getByRole('radio', { name: /5:00 p\. m\..*Sala 2\b/ }).or(p2.getByRole('button', { name: /5:00 p\. m\..*Sala 2\b/ })).first().click();
  const asiento = p2.getByRole('grid').getByRole('button', { name: /^Fila H, asiento 1,/ });
  await asiento.click({ timeout: 15_000 });
  await p2.getByRole('button', { name: /confirmar|cambiar/i }).last().click();
  await expect(p2.getByRole('img', { name: /qr/i }).first()).toBeVisible({ timeout: 20_000 });
  const despues = await como(request, dos, 'GET', `/compras/${c2.id}`);
  const c = despues.cuerpo.compra ?? despues.cuerpo;
  const vigentes = c.entradas.filter((e: any) => e.estado === 'vigente');
  expect(vigentes.map((e: any) => String(e.funcion?.id ?? e.funcion_id)), despues.texto).toEqual([segunda]);
  expect(c.estado).toBe('completada');
  await ctx1.close();
  await ctx2.close();
});

