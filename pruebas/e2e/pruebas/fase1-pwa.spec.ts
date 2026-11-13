// Fase 1, T-014: CA-RNF-USA-01-1 y CA-RNF-USA-05-1.
import { test, expect } from '@playwright/test';
import { reinicio, semilla } from './apoyo';

test('CA-RNF-USA-01-1 la aplicacion es instalable: manifiesto, iconos y service worker', async ({ page, request, browserName }) => {
  await page.goto('/');
  const href = await page.locator('link[rel="manifest"]').getAttribute('href');
  expect(href, 'falta <link rel="manifest">').toBeTruthy();
  const urlManifiesto = new URL(href!, page.url()).toString();
  const r = await request.get(urlManifiesto);
  expect(r.ok()).toBeTruthy();
  const m = await r.json();
  // E12 §7
  expect(m.name).toBe('Kuntur Cines');
  expect(m.display).toBe('standalone');
  expect(m.lang).toBe('es-PE');
  expect(m.start_url).toBe('/');
  expect(m.theme_color, 'color de tema').toBeTruthy();
  const tamanos = (m.icons ?? []).map((i: any) => String(i.sizes));
  expect(tamanos.some((s: string) => s.includes('192x192'))).toBeTruthy();
  expect(tamanos.some((s: string) => s.includes('512x512'))).toBeTruthy();
  expect((m.icons ?? []).some((i: any) => String(i.purpose ?? '').includes('maskable'))).toBeTruthy();
  for (const icono of m.icons) {
    const ri = await request.get(new URL(icono.src, urlManifiesto).toString());
    expect(ri.ok(), `icono ${icono.src}`).toBeTruthy();
    expect(ri.headers()['content-type']).toMatch(/^image\//);
  }

  const estado = await page.evaluate(async () => {
    const reg = await Promise.race([
      navigator.serviceWorker.ready,
      new Promise<null>((r) => setTimeout(() => r(null), 15_000)),
    ]);
    return reg ? (reg.active?.state ?? 'sin activo') : 'sin registro';
  });
  expect(['activated', 'activating']).toContain(estado);

  if (browserName === 'chromium') {
    // Criterio de instalacion de Chromium (CA-RNF-USA-01-1).
    const cdp = await page.context().newCDPSession(page);
    const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors');
    expect(installabilityErrors, JSON.stringify(installabilityErrors)).toEqual([]);
  }
});

// Horas de inicio de la cartelera semilla (V03 §3.6), en Lima y vistas desde Tokio (+14 h).
const HORAS_LIMA = ['11:00 a. m.', '2:00 p. m.', '5:00 p. m.', '8:00 p. m.', '11:00 p. m.'];
const HORAS_TOKIO = ['1:00 a. m.', '4:00 a. m.', '7:00 a. m.', '10:00 a. m.', '1:00 p. m.'];

function horasEnTexto(texto: string): string[] {
  const normal = texto.replace(/[  ]/g, ' ');
  return [...normal.matchAll(/\b(\d{1,2}:\d{2}) ?([ap])\. ?m\./g)].map((m) => `${m[1]} ${m[2]}. m.`);
}

test.describe('CA-RNF-USA-05-1 formatos', () => {
  test.use({ timezoneId: 'Asia/Tokyo', locale: 'en-US' });

  test('CA-RNF-USA-05-1 montos S/ 18.50, horas de Lima con el navegador en otra zona, textos en espanol', async ({ page, request }) => {
    await reinicio(request, 'base');
    const s = await semilla(request);
    await page.goto(`/pelicula/${s.pelicula('andes')}`);
    await expect(page.getByText(/S\/\s?\d/).first()).toBeVisible({ timeout: 15_000 });
    const texto = (await page.locator('body').innerText()).replace(/[  ]/g, ' ');

    const montos = [...texto.matchAll(/S\/ ?[\d.,]+/g)].map((m) => m[0]);
    expect(montos.length).toBeGreaterThan(0);
    for (const monto of montos) expect(monto).toMatch(/^S\/ \d{1,3}(,\d{3})*\.\d{2}$/);

    const horas = horasEnTexto(texto);
    expect(horas.length, 'la ficha no muestra horas de funciones').toBeGreaterThan(0);
    expect(horas.some((h) => HORAS_LIMA.includes(h)), `horas: ${horas}`).toBeTruthy();
    expect(horas.filter((h) => HORAS_TOKIO.includes(h)), 'horas en la zona del navegador').toEqual([]);

    expect(await page.locator('html').getAttribute('lang')).toMatch(/^es/);
    expect(texto).not.toMatch(/\b(Loading|Buy|Tickets|Showtimes|Sign in|Log in|Seats|Cancel|Error)\b/);
  });
});
