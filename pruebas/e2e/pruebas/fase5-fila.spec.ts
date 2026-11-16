// Fase 5, T-038: sala de espera en la web.
//
// CA-RF-CLI-06-5: la pantalla de fila muestra posicion y espera estimada, y pasa
//   sola al mapa al ser admitido.
// E12 §6 FILA_AGOTADA (y CA-RNF-ESP-04-1, "todo cliente lo ve en <= 10 s"): quien
//   espera ve "Las entradas de esta preventa se agotaron" cuando se vende todo.
//
// Datos: una preventa propia por prueba (V03 §2, POST /funciones con `preventa`),
// con ritmo bajo y clientes por la API delante, en una funcion de pasado manana a
// las 7:30 a. m. (antes de la primera funcion de la cartelera semilla, RN-02).
// Sin mover el reloj: la fila admite con el tick real (cada 1 s).
//
// La pantalla aun no existe (/fila/:ambito responde "Esta pagina no existe"; T-038).
// Suposiciones (duda 65): se llega desde la ficha (paso 1 real: combo "Sede", grupos
// "Dia" y "Horario", enlace "Elegir asientos", E12 §2); la ruta es /fila/...; la
// pantalla dice "posicion" con un numero y la espera con "espera" o "estimad" y una
// unidad de tiempo; el aviso de agotado es el texto de E12 §6.
//
// Corre en los tres motores (sin camara ni permisos especiales).
import { test, expect, type APIRequestContext, type Page } from '@playwright/test';
import { API, prueba, reinicio, semilla } from './apoyo';
import { como, entrarComo, type Sesion } from './apoyo-fase4';

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const LIMA_MS = -5 * 3600_000; // America/Lima, sin horario de verano

function limpiar(valor: string, nombre: string): string {
  const v = (valor ?? '').startsWith(`${nombre}=`) ? valor.slice(nombre.length + 1) : valor ?? '';
  return v.split(';')[0];
}

async function clientes(req: APIRequestContext, cantidad: number): Promise<Sesion[]> {
  const prefijo = `e2efila${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
  const { items } = await prueba<{ items: any[] }>(req, 'POST', '/sesiones', { cantidad, prefijo });
  return items.map((s) => ({ cuentaId: s.cuenta_id, sesion: limpiar(s.cookie_sesion, 'kc_sesion'), csrf: limpiar(s.csrf, 'kc_csrf'), correo: s.correo }));
}

/** Pasado manana a las 7:30 a. m. de Lima, en segundos desde ahora (el reloj de prueba esta en desfase 0 tras el reinicio). */
function pasadoMananaTemprano(): { segundos: number; dia: Date } {
  const lima = new Date(Date.now() + LIMA_MS);
  const objetivo = Date.UTC(lima.getUTCFullYear(), lima.getUTCMonth(), lima.getUTCDate() + 2, 12, 30); // 7:30 en Lima
  // +30 s: el servidor suma `inicia_en_seg` a su propio `ahora` (con milisegundos). Con un
  // redondeo exacto la funcion podia caer a las 7:29:59 y mostrarse "7:29" (duda 220).
  return { segundos: Math.ceil((objetivo - Date.now()) / 1000) + 30, dia: new Date(objetivo + LIMA_MS) };
}

async function preventaPropia(req: APIRequestContext, pelicula: string, sala: number, ritmo: number) {
  const { segundos, dia } = pasadoMananaTemprano();
  const fn = await prueba<any>(req, 'POST', '/funciones', {
    pelicula, sede_codigo: 'LOL', sala_numero: sala, inicia_en_seg: segundos, estado: 'programada',
    preventa: { inicia_en_seg: 0, ritmo_admision_por_min: ritmo, max_asientos_por_compra: 10, max_asientos_por_cuenta: 10 },
  });
  expect(String(fn.ambito_fila)).toMatch(/^preventa-/);
  await expect.poll(async () => (await (await req.get(`${API}/filas/${fn.ambito_fila}/estado`)).json()).estado, { timeout: 15_000 })
    .toBe('abierta');
  return { fid: String(fn.funcion_id), ambito: String(fn.ambito_fila), dia, sala };
}

async function turno(req: APIRequestContext, s: Sesion, ambito: string) {
  const r = await como(req, s, 'POST', `/filas/${ambito}/turnos`);
  expect(r.estado, r.texto).toBe(200);
  return r.cuerpo;
}

/** Paso 1 real (E12 §2): sede, dia y horario en la ficha; luego "Elegir asientos". */
async function irDesdeLaFicha(page: Page, peliculaId: string, dia: Date, sala: number) {
  await page.goto(`/pelicula/${peliculaId}`);
  const sede = page.getByRole('combobox', { name: /sede/i });
  await expect(sede).toBeVisible({ timeout: 15_000 });
  await sede.selectOption({ label: 'Los Olivos' });
  await page.getByRole('group', { name: /d[ií]a/i })
    .getByRole('button', { name: new RegExp(`\\b${dia.getUTCDate()} ${MESES[dia.getUTCMonth()]}$`) }).click();
  await page.getByRole('group', { name: /horario/i })
    .getByRole('button', { name: new RegExp(`^7:30 a\\. m\\..*Sala ${sala}\\b`) }).click();
  await page.getByRole('link', { name: /elegir asientos/i }).click();
}

test.beforeAll(async ({ request }) => {
  await reinicio(request);
});

test('CA-RF-CLI-06-5 la sala de espera muestra posicion y espera, y pasa sola al mapa', async ({ browser, request }) => {
  test.setTimeout(240_000);
  const s = await semilla(request);
  // Ritmo 6/min (una admision cada 10 s) y 3 clientes delante: unos 30 s de espera.
  const p = await preventaPropia(request, 'robotito', 7, 6);
  for (const c of await clientes(request, 3)) await turno(request, c, p.ambito);

  const [yo] = await clientes(request, 1);
  const ctx = await browser.newContext();
  await entrarComo(ctx, yo);
  const page = await ctx.newPage();
  await irDesdeLaFicha(page, s.pelicula('robotito'), p.dia, p.sala);

  await expect(page).toHaveURL(/\/fila\//, { timeout: 15_000 });
  await expect(page.getByText(/posici[oó]n[^0-9]*\d+/i).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/(espera|estimad)[^]*\d+\s*(s\b|seg|min)/i).first()).toBeVisible();

  // Pasa sola al mapa (paso 2), sin que la persona toque nada.
  await expect(page).toHaveURL(new RegExp(`/funcion/${p.fid}/asientos`), { timeout: 150_000 });
  await expect(page.getByRole('grid')).toBeVisible({ timeout: 15_000 });
  await ctx.close();
});

test('E12 §6 FILA_AGOTADA: quien espera ve el aviso de agotado en <= 10 s', async ({ browser, request }) => {
  test.setTimeout(240_000);
  const s = await semilla(request);
  // Sala Prime (60 butacas); ritmo 1/min y 3 delante: la persona sigue esperando mientras se vende todo.
  const p = await preventaPropia(request, 'quipu', 9, 1);
  for (const c of await clientes(request, 3)) await turno(request, c, p.ambito);

  const [yo] = await clientes(request, 1);
  const ctx = await browser.newContext();
  await entrarComo(ctx, yo);
  const page = await ctx.newPage();
  await irDesdeLaFicha(page, s.pelicula('quipu'), p.dia, p.sala);
  await expect(page).toHaveURL(/\/fila\//, { timeout: 15_000 });
  await expect(page.getByText(/posici[oó]n/i).first()).toBeVisible({ timeout: 15_000 });

  // Se venden las 6 filas de 10 por la API, con pase directo (V03 §2).
  const compradores = await clientes(request, 6);
  await prueba(request, 'POST', '/pases', { ambito: p.ambito, cuenta_ids: compradores.map((c) => c.cuentaId) });
  for (const [i, c] of compradores.entries()) {
    const fila = 'ABCDEF'[i];
    const hecha = await prueba<any>(request, 'POST', '/compras-completadas', {
      cuenta_id: c.cuentaId, funcion_id: p.fid, etiquetas: Array.from({ length: 10 }, (_, k) => `${fila}-${k + 1}`),
      // F-1 es silla de ruedas en la sala Prime (V03 §3.2): solo `discapacidad` (E07 §6.1, duda 219).
      ...(fila === 'F' ? { tipos: ['discapacidad', ...Array(9).fill('adulto')] } : {}),
    });
    expect((hecha.compra ?? hecha).estado).toBe('completada');
  }
  await expect(page.getByText(/las entradas de esta preventa se agotaron/i)).toBeVisible({ timeout: 10_000 });
  await ctx.close();
});
