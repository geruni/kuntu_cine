// Apoyo de las pruebas E2E de la fase 4 (taquilla, lector de puerta, aforo).
//
// Camara simulada (V03 §4, "Validar sin conexion"): un lienzo hace de camara.
// `addInitScript` reemplaza `navigator.mediaDevices.getUserMedia` por
// `canvas.captureStream()` y expone `window.__kcCamara.mostrar(png_base64)`.
// Asi cada lectura muestra un QR distinto sin relanzar el navegador. En
// Chromium existe ademas `--use-file-for-fake-video-capture=<.y4m>`, pero es un
// solo archivo por proceso; el lienzo funciona igual en Chromium, Firefox y
// WebKit (los tres tienen `HTMLCanvasElement.captureStream`).
//
// Imagen del QR: no hay codificador QR entre las dependencias de las pruebas.
// La imagen la dibuja la propia web del cliente en "Mis entradas" (E12 §7: el
// QR se dibuja en el dispositivo); para un token falsificado, la prueba cambia
// `token_qr` en la respuesta de la API antes de que llegue a la pagina. Cada
// imagen se decodifica con jsQR y debe decir exactamente el token pedido.
import { expect, type APIRequestContext, type Browser, type BrowserContext, type Page } from '@playwright/test';
import jsQR from 'jsqr';
import { PNG } from 'pngjs';
import { readFileSync, existsSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';
import { API, cabecerasModificar, prueba } from './apoyo';

export const BASE = process.env.KC_URL_PUBLICA ?? 'https://localhost:8443';

const SIMULADOR = process.env.KC_URL_SIMULADOR ?? 'http://localhost:9000';

/** Variable KC_* del entorno o de `.env` (E02 §12). */
export function variable(clave: string): string {
  if (process.env[clave]) return process.env[clave]!;
  const env = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', '.env');
  if (existsSync(env)) {
    for (const linea of readFileSync(env, 'utf-8').split('\n')) {
      if (linea.startsWith(`${clave}=`)) return linea.slice(clave.length + 1).trim().replace(/^['"]|['"]$/g, '');
    }
  }
  throw new Error(`falta ${clave} (make preparar)`);
}

export type Sesion = { cuentaId: string; sesion: string; csrf: string; correo: string };

function limpiar(valor: string, nombre: string): string {
  const v = (valor ?? '').startsWith(`${nombre}=`) ? valor.slice(nombre.length + 1) : valor ?? '';
  return v.split(';')[0];
}

export async function sesionPersonal(req: APIRequestContext, correo: string): Promise<Sesion> {
  const s = await prueba<any>(req, 'POST', '/sesiones-personal', { correo });
  return { cuentaId: s.cuenta_id, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf, 'kc_csrf'), correo };
}

export async function clienteConPase(req: APIRequestContext, funcionId: string, prefijo: string): Promise<Sesion> {
  const detalle = await (await req.get(`${API}/funciones/${funcionId}`)).json();
  const ambito = detalle.ambito_fila ?? 'general';
  const correo = `${prefijo}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@prueba.kuntur`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { correos: [correo] });
  const s = items[0];
  await prueba(req, 'POST', '/pases', { ambito, cuenta_ids: [s.cuenta_id] });
  return { cuentaId: s.cuenta_id, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf, 'kc_csrf'), correo };
}

export async function entrarComo(ctx: BrowserContext, s: Sesion) {
  await ctx.addCookies([
    { name: 'kc_sesion', value: s.sesion, url: BASE, httpOnly: true, secure: true, sameSite: 'Lax' },
    { name: 'kc_csrf', value: s.csrf, url: BASE, secure: true, sameSite: 'Lax' },
  ]);
}

/** Peticion a la API publica con la sesion `s` (cookies y X-KC-CSRF a mano). */
export async function como(
  req: APIRequestContext, s: Sesion, metodo: 'GET' | 'POST' | 'DELETE', ruta: string, datos?: unknown,
  extra: Record<string, string> = {},
) {
  const r = await req.fetch(`${API}${ruta}`, {
    method: metodo,
    data: datos,
    headers: { ...cabecerasModificar(s.csrf), Cookie: `kc_sesion=${s.sesion}; kc_csrf=${s.csrf}`, ...extra },
  });
  const texto = await r.text();
  let cuerpo: any = null;
  try { cuerpo = texto ? JSON.parse(texto) : null; } catch { cuerpo = texto; }
  return { estado: r.status(), cuerpo, texto };
}

export async function comprar(req: APIRequestContext, funcionId: string, etiquetas: string[], tipos?: string[]) {
  const cliente = await clienteConPase(req, funcionId, 'e2e-puerta');
  const hecha = await prueba<any>(req, 'POST', '/compras-completadas', {
    cuenta_id: cliente.cuentaId, funcion_id: funcionId, etiquetas, ...(tipos ? { tipos } : {}),
  });
  const compra = hecha.compra ?? hecha;
  expect(compra.estado, JSON.stringify(compra).slice(0, 300)).toBe('completada');
  return { cliente, compra, entradas: compra.entradas as any[] };
}

/** Paga como la web: token de Yape aprobado en el simulador (E08 §5.1) y `Idempotency-Key`. */
export async function pagarConYape(req: APIRequestContext, s: Sesion, compraId: string) {
  const t = await req.post(`${SIMULADOR}/pasarela/v1/tokens`, {
    headers: { Authorization: `Bearer ${variable('KC_PASARELA_CLAVE_PUBLICA')}` },
    data: { medio: 'yape', celular: '987654321', codigo: '123456' },
  });
  expect(t.status(), await t.text()).toBe(201);
  const { token } = await t.json();
  return como(req, s, 'POST', `/compras/${compraId}/pagos`, { medio: 'yape', token }, { 'Idempotency-Key': randomUUID() });
}

// --- tokens falsos (E09 §9.1; V03 §4 "QR falsificado") ----------------------------------
const b64url = (b: Buffer) => b.toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

export function conCargaAlterada(token: string, cambios: Record<string, unknown> = { a: 'Z-99' }): string {
  const [pre, kid, carga, firma] = token.split('.');
  const datos = JSON.parse(Buffer.from(carga.replace(/-/g, '+').replace(/_/g, '/'), 'base64').toString('ascii'));
  const nuevo = { ...datos, ...cambios };
  const orden = ['e', 'f', 's', 'l', 'a', 't', 'd', 'i', 'm'];
  const json = JSON.stringify(Object.fromEntries(orden.filter((k) => k in nuevo).map((k) => [k, nuevo[k]])));
  return `${pre}.${kid}.${b64url(Buffer.from(json, 'ascii'))}.${firma}`;
}

// --- imagenes de QR dibujadas por la web del cliente --------------------------------------
function cambiarTokens(valor: any, token: string): any {
  if (Array.isArray(valor)) return valor.map((v) => cambiarTokens(v, token));
  if (valor && typeof valor === 'object') {
    return Object.fromEntries(Object.entries(valor).map(([k, v]) => [k, k === 'token_qr' ? token : cambiarTokens(v, token)]));
  }
  return valor;
}

export class Pintor {
  private ctx: BrowserContext;
  private page: Page;
  private etiqueta: string;
  private token: { v: string };

  private constructor(ctx: BrowserContext, page: Page, etiqueta: string, token: { v: string }) {
    this.ctx = ctx;
    this.page = page;
    this.etiqueta = etiqueta;
    this.token = token;
  }

  /** Un cliente con una entrada propia, cuya pantalla "Mis entradas" dibuja el token que se le pida. */
  static async crear(browser: Browser, req: APIRequestContext, funcionId: string, etiqueta: string): Promise<Pintor> {
    const { cliente } = await comprar(req, funcionId, [etiqueta]);
    // Sin service worker: sus peticiones no pasan por page.route y la pagina veria el token real.
    const ctx = await browser.newContext({ viewport: { width: 420, height: 900 }, serviceWorkers: 'block' });
    await entrarComo(ctx, cliente);
    const page = await ctx.newPage();
    const token = { v: '' };
    await page.route(/\/api\/v1\/(yo\/entradas|entradas\/[^/]+$)/, async (ruta) => {
      const r = await ruta.fetch();
      let cuerpo: any;
      try { cuerpo = await r.json(); } catch { return ruta.fulfill({ response: r }); }
      await ruta.fulfill({ response: r, json: token.v ? cambiarTokens(cuerpo, token.v) : cuerpo });
    });
    return new Pintor(ctx, page, etiqueta, token);
  }

  async imagen(token: string): Promise<Buffer> {
    this.token.v = token;
    const limite = Date.now() + 30_000;
    let ultimo: string | null = null;
    while (Date.now() < limite) {
      await this.page.goto('/');
      await this.page.getByRole('link', { name: /mis entradas/i }).first().click();
      await expect(this.page.getByText(this.etiqueta).first()).toBeVisible({ timeout: 15_000 });
      let qr = this.page.getByRole('img', { name: /qr/i }).first();
      if (!(await qr.isVisible().catch(() => false))) {
        await this.page.getByText(this.etiqueta).first().click();
        qr = this.page.getByRole('img', { name: /qr/i }).first();
      }
      await expect(qr).toBeVisible({ timeout: 10_000 });
      const png = await qr.screenshot();
      const p = PNG.sync.read(png);
      ultimo = jsQR(new Uint8ClampedArray(p.data), p.width, p.height)?.data ?? null;
      if (ultimo === token) return png;
    }
    throw new Error(`la web no dibujo el QR pedido (leido: ${ultimo?.slice(0, 40)}…)`);
  }

  async cerrar() { await this.ctx.close(); }
}

// --- camara simulada ---------------------------------------------------------------------
// Lo aprendido en WebKit (duda 191 de la implementadora):
// - asignar `navigator.mediaDevices.getUserMedia` en la instancia no siempre
//   tapa la funcion nativa: se reemplaza tambien en `MediaDevices.prototype`;
// - `createImageBitmap(new Blob(...))` a veces no lee el Blob. El PNG se
//   decodifica en Node con pngjs y la pagina solo recibe los pixeles RGBA, que
//   pinta con `putImageData`: no carga nada, asi que no depende de la CSP.
export async function instalarCamara(ctx: BrowserContext) {
  await ctx.addInitScript(() => {
    const lienzo = document.createElement('canvas');
    lienzo.width = 640;
    lienzo.height = 480;
    const g = lienzo.getContext('2d')!;
    let imagen: HTMLCanvasElement | null = null;
    const pintar = () => {
      g.imageSmoothingEnabled = false;
      g.fillStyle = '#ffffff';
      g.fillRect(0, 0, lienzo.width, lienzo.height);
      if (imagen) {
        const lado = 440;
        g.drawImage(imagen, (lienzo.width - lado) / 2, (lienzo.height - lado) / 2, lado, lado);
      }
    };
    setInterval(pintar, 40);
    pintar();
    const flujo = (lienzo as any).captureStream(25) as MediaStream;
    (window as any).__kcCamara = {
      mostrar(ancho: number, alto: number, rgbaBase64: string) {
        const bin = atob(rgbaBase64);
        const px = new Uint8ClampedArray(bin.length);
        for (let i = 0; i < bin.length; i++) px[i] = bin.charCodeAt(i);
        const c = document.createElement('canvas');
        c.width = ancho;
        c.height = alto;
        c.getContext('2d')!.putImageData(new ImageData(px, ancho, alto), 0, 0);
        imagen = c;
        pintar();
      },
      vaciar() { imagen = null; pintar(); },
    };
    const md = navigator.mediaDevices as any;
    if (md) {
      const original = md.getUserMedia?.bind(md);
      const falso = async (c: MediaStreamConstraints) => (c && c.video ? flujo.clone() : original(c));
      const dispositivos = async () => [
        { deviceId: 'kc-camara', groupId: 'kc', kind: 'videoinput', label: 'Camara de prueba', toJSON() { return this; } },
      ];
      const reemplazar = (o: any) => {
        if (!o) return;
        try {
          Object.defineProperty(o, 'getUserMedia', { value: falso, configurable: true, writable: true });
          Object.defineProperty(o, 'enumerateDevices', { value: dispositivos, configurable: true, writable: true });
        } catch { /* propiedad no configurable: queda la otra */ }
      };
      reemplazar(Object.getPrototypeOf(md));
      reemplazar(md);
    }
  });
}

export async function mostrarQr(page: Page, png: Buffer) {
  const p = PNG.sync.read(png);
  await page.evaluate(
    ([w, h, b64]) => (window as any).__kcCamara.mostrar(w, h, b64),
    [p.width, p.height, Buffer.from(p.data).toString('base64')] as const,
  );
}

export async function vaciarCamara(page: Page) {
  await page.evaluate(() => (window as any).__kcCamara.vaciar());
}

/** Solo Chromium conoce el permiso `camera`; en WebKit pedirlo deja roto el
 * contexto (duda 191) y Firefox lo ignora. Con la camara simulada no hace falta. */
export async function permitirCamara(ctx: BrowserContext, navegador: string) {
  if (navegador === 'chromium') await ctx.grantPermissions(['camera']);
}
