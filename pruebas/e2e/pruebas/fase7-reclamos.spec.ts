// Fase 7, T-051 (G01: "extremo a extremo: presentar un reclamo y verlo respondido") y la parte
// E2E de CA-RNF-LEG-03-1 (el enlace al Libro de Reclamaciones en el pie de toda pantalla del
// area cliente; el formulario exige los campos de E07 §10.1).
//
// Las pantallas aun no existen (T-051). Supuestos a partir de E12 §3 y §11 (duda 97):
//   - pie del area cliente: enlace /libro de reclamaciones/;
//   - formulario: radios "Reclamo"/"Queja" y "Producto"/"Servicio"; combo /sede/; campos por su
//     etiqueta (/nombre/, /n[uú]mero de documento|dni/, /domicilio/, /tel[eé]fono/, /correo/,
//     /monto/, /descripci[oó]n|detalle/, /pedido/); boton /enviar|presentar|registrar/;
//   - constancia en pantalla con el numero LR-AAAA-NNNNNN y el codigo de seguimiento;
//   - seguimiento: campos /n[uú]mero/ y /c[oó]digo/ y boton /consultar|buscar|ver/;
//   - gestion: enlace "Reclamos"; el reclamo por su numero; botones /atender/ y /responder/,
//     campo /respuesta/ y boton /enviar/.
// El estado se espera en la API (duda 293), no solo por un texto. Sin `page.reload` (duda 231)
// ni `isVisible` como espera (duda 177).
import { test, expect, type Page, type BrowserContext, type APIRequestContext } from '@playwright/test';
import { API, prueba, reinicio } from './apoyo';
import { como, entrarComo, sesionPersonal, type Sesion } from './apoyo-fase4';

const RESPUESTA = 'Lamentamos la demora. Devolvimos el importe y reforzamos el control de horarios de la sala.';

async function clienteNuevo(req: APIRequestContext, prefijo: string): Promise<Sesion> {
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const s = items[0];
  const limpiar = (v: string, n: string) => v.replace(`${n}=`, '').split(';')[0];
  return { cuentaId: s.cuenta_id, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf, 'kc_csrf'), correo };
}

async function abrir(ctx: BrowserContext, s: Sesion | null, ruta = '/'): Promise<Page> {
  if (s) await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await page.goto(ruta);
  return page;
}

function enlaceLibro(page: Page) {
  return page.getByRole('contentinfo').getByRole('link', { name: /libro de reclamaciones/i });
}

async function llenarReclamo(page: Page, datos: Record<string, string>) {
  await page.getByRole('radio', { name: /^reclamo/i }).check();
  await page.getByRole('combobox', { name: /sede/i }).selectOption({ label: 'Los Olivos' });
  await page.getByLabel(/^nombre/i).first().fill(datos.nombre);
  await page.getByLabel(/n[uú]mero de documento|dni/i).first().fill(datos.dni);
  await page.getByLabel(/domicilio/i).fill(datos.domicilio);
  await page.getByLabel(/tel[eé]fono/i).fill(datos.telefono);
  const correo = page.getByLabel(/correo/i).first();
  if ((await correo.inputValue()) === '') await correo.fill(datos.correo);
  await page.getByRole('radio', { name: /servicio/i }).check();
  await page.getByLabel(/monto/i).fill('18.00');
  await page.getByLabel(/descripci[oó]n|detalle/i).first().fill('La funcion empezo 25 minutos tarde y nadie aviso a los asistentes.');
  await page.getByLabel(/pedido/i).fill('Que se devuelva el importe de la entrada.');
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
});

test('CA-RNF-LEG-03-1 el pie de las pantallas del cliente enlaza el Libro de Reclamaciones', async ({ browser, request }) => {
  const cliente = await clienteNuevo(request, 'e2e-pie');
  const ctx = await browser.newContext();
  const page = await abrir(ctx, cliente);
  for (const ruta of ['/', '/entradas', '/compras', '/cuenta', '/notificaciones']) {
    await page.goto(ruta);
    await expect(enlaceLibro(page), `pie de ${ruta}`).toBeVisible({ timeout: 15_000 });
  }
  // El formulario no se envia vacio (exige los campos de E07 §10.1).
  await enlaceLibro(page).click();
  const enviar = page.getByRole('button', { name: /enviar|presentar|registrar/i }).first();
  await expect(enviar).toBeVisible({ timeout: 15_000 });
  await enviar.click();
  await expect(page.getByText(/obligatori|completa|requerid/i).first()).toBeVisible({ timeout: 10_000 });
  const mios = await como(request, cliente, 'GET', '/yo/reclamos');
  expect(mios.cuerpo?.items ?? [], mios.texto).toHaveLength(0);
  await ctx.close();
});

test('T-051 un cliente presenta un reclamo y lo ve respondido por el supervisor de la sede', async ({ browser, request }) => {
  const cliente = await clienteNuevo(request, 'e2e-reclamo');
  const datos = {
    nombre: 'Rosa Ccori Mamani', dni: `4${Math.floor(1_000_000 + Math.random() * 8_999_999)}`,
    domicilio: 'Jr. Las Retamas 245, Los Olivos', telefono: '987654321', correo: cliente.correo,
  };

  // 1. El cliente lo presenta desde el pie.
  const ctxC = await browser.newContext();
  const pc = await abrir(ctxC, cliente);
  await enlaceLibro(pc).click();
  await llenarReclamo(pc, datos);
  await pc.getByRole('button', { name: /enviar|presentar|registrar/i }).first().click();
  let numero = '';
  await expect.poll(async () => {
    const r = await como(request, cliente, 'GET', '/yo/reclamos');
    numero = (r.cuerpo?.items ?? [])[0]?.numero ?? '';
    return numero;
  }, { timeout: 15_000 }).toMatch(/^LR-\d{4}-\d{6}$/);
  await expect(pc.getByText(numero).first()).toBeVisible({ timeout: 15_000 }); // constancia en pantalla
  const textoConstancia = await pc.locator('main').innerText();
  const codigo = (textoConstancia.match(/c[oó]digo de seguimiento[^A-Za-z0-9]*([A-Za-z0-9_-]{6,})/i) ?? [])[1];
  expect(codigo, `codigo de seguimiento en la constancia: ${textoConstancia.slice(0, 400)}`).toBeTruthy();

  // 2. El supervisor de LOL lo atiende y lo responde desde gestion.
  const sup = await sesionPersonal(request, 'supervisor.lol@prueba.kuntur');
  const ctxS = await browser.newContext();
  const ps = await abrir(ctxS, sup, '/gestion');
  await ps.getByRole('link', { name: /^reclamos$/i }).click({ timeout: 15_000 });
  const fila = ps.getByRole('row').filter({ hasText: numero })
    .or(ps.getByRole('listitem').filter({ hasText: numero }))
    .or(ps.getByRole('article').filter({ hasText: numero })).first();
  await expect(fila).toBeVisible({ timeout: 15_000 });
  await fila.getByRole('button', { name: /atender|ver|abrir/i }).or(fila.getByRole('link', { name: /atender|ver|abrir|LR-/i })).first().click();
  const atender = ps.getByRole('button', { name: /atender|en atenci[oó]n/i });
  // Esperar al detalle antes de decidir: `count()` no espera, y con el detalle aun sin dibujar
  // se saltaba "Atender" y se respondia un reclamo `registrado` (duda 359, sobre todo en Firefox).
  await expect(atender.or(ps.getByLabel(/respuesta/i)).first()).toBeVisible({ timeout: 15_000 });
  if (await atender.count()) {
    await atender.first().click();
    await expect.poll(async () => (await request.get(`${API}/reclamos/${numero}?codigo_seguimiento=${encodeURIComponent(codigo!)}`)
      .then((r) => r.json())).estado, { timeout: 15_000 }).toBe('en_atencion');
  }
  await ps.getByLabel(/respuesta/i).fill(RESPUESTA);
  await ps.getByRole('button', { name: /enviar|responder/i }).last().click();
  await expect.poll(async () => (await request.get(`${API}/reclamos/${numero}?codigo_seguimiento=${encodeURIComponent(codigo!)}`)
    .then((r) => r.json())).estado, { timeout: 15_000 }).toBe('respondido');

  // 3. El cliente ve la respuesta en el seguimiento.
  await pc.goto('/');
  await enlaceLibro(pc).click();
  await pc.getByRole('link', { name: /seguimiento|consultar/i }).or(pc.getByRole('tab', { name: /seguimiento|consultar/i })).first().click();
  await pc.getByLabel(/n[uú]mero/i).first().fill(numero);
  await pc.getByLabel(/c[oó]digo/i).first().fill(codigo!);
  await pc.getByRole('button', { name: /consultar|buscar|ver/i }).first().click();
  await expect(pc.getByText(/respondido/i).first()).toBeVisible({ timeout: 15_000 });
  await expect(pc.getByText(RESPUESTA)).toBeVisible();
  await ctxC.close();
  await ctxS.close();
});
