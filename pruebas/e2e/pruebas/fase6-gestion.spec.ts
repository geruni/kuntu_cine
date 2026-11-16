// Fase 6, T-045 (E12 §3, area `gestion`): publicar un cambio grande de precios con la
// aprobacion de un segundo gerente (RN-21, E09 §2.6, E10 §5). Dos contextos de navegador:
// `gerente1` y `gerente2`.
//
// Hoy (sin T-045) la pantalla de precios no existe. Supuestos a partir de E12 §3 (duda 84):
//   - `/gestion` enlaza "Precios" y "Aprobaciones" (como hoy enlaza "Aforo");
//   - "Precios" tiene /nueva versi[oó]n/; el editor muestra los precios base por sede,
//     formato y clase, con un campo por monto; /guardar/ y /publicar/;
//   - al publicar un cambio grande, la pantalla avisa que /requiere aprobaci[oó]n/ u /otro gerente/;
//   - "Aprobaciones" lista la solicitud con /aprobar/; quien la pidio no puede aprobarla.
// El criterio se verifica por la API (E07 §13): la version queda `pendiente_aprobacion`
// hasta que `gerente2` aprueba y entonces es la vigente.
import { test, expect, type Page } from '@playwright/test';
import { reinicio } from './apoyo';
import { como, entrarComo, sesionPersonal, type Sesion } from './apoyo-fase4';

async function gestion(browser: any, s: Sesion): Promise<Page> {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await entrarComo(ctx, s);
  const page = await ctx.newPage();
  await page.goto('/gestion');
  return page;
}

async function ir(page: Page, nombre: RegExp) {
  const enlace = page.getByRole('link', { name: nombre }).first();
  await expect(enlace).toBeVisible({ timeout: 15_000 }); // se espera el enlace antes del clic (duda 177)
  await enlace.click();
}

test.beforeAll(async ({ request }) => {
  await reinicio(request, 'base');
});

test('T-045 un cambio grande de precios se publica con la aprobacion de otro gerente', async ({ browser, request }) => {
  const g1 = await sesionPersonal(request, 'gerente1@prueba.kuntur');
  const g2 = await sesionPersonal(request, 'gerente2@prueba.kuntur');
  const antes = await como(request, g1, 'GET', '/admin/versiones-precios');
  expect(antes.estado, antes.texto).toBe(200);
  const vigenteAntes = String(antes.cuerpo.vigente_id);

  // gerente1: version nueva con Los Olivos 2D regular de 18,00 a 24,00 (+33 %, CA-RF-GER-08-1).
  const p1 = await gestion(browser, g1);
  await ir(p1, /precios/i);
  await p1.getByRole('button', { name: /nueva versi[oó]n/i }).click();
  const fila = p1.getByRole('row').filter({ hasText: /Los Olivos/ }).filter({ hasText: /2D/ }).filter({ hasText: /regular/i }).first();
  await expect(fila).toBeVisible({ timeout: 15_000 });
  const monto = fila.getByRole('textbox', { name: /monto|base|precio/i }).or(fila.getByRole('spinbutton', { name: /monto|base|precio/i })).first();
  await expect(monto).toHaveValue(/^18(\.00)?$/);
  await monto.fill('24.00');
  await p1.getByRole('button', { name: /guardar/i }).click();
  await p1.getByRole('button', { name: /^publicar/i }).first().click();
  await p1.getByRole('button', { name: /^publicar|confirmar/i }).last().click(); // fecha de vigencia: la propuesta
  await expect(p1.getByText(/requiere aprobaci[oó]n|otro gerente|pendiente de aprobaci[oó]n/i).first()).toBeVisible({ timeout: 15_000 });

  const versiones = await como(request, g1, 'GET', '/admin/versiones-precios');
  const pendiente = (versiones.cuerpo.items as any[]).find((v) => v.estado === 'pendiente_aprobacion');
  expect(pendiente, versiones.texto).toBeTruthy();
  expect(String(versiones.cuerpo.vigente_id)).toBe(vigenteAntes); // el precio vigente no cambia

  // gerente1 no puede aprobar su propia solicitud (E10 §5).
  await ir(p1, /aprobaciones/i);
  const propia = p1.getByRole('row').filter({ hasText: /precio/i }).or(p1.getByRole('listitem').filter({ hasText: /precio/i })).first();
  await expect(propia).toBeVisible({ timeout: 15_000 });
  const aprobarPropia = propia.getByRole('button', { name: /aprobar/i });
  if (await aprobarPropia.count()) {
    if (await aprobarPropia.isEnabled()) {
      await aprobarPropia.click();
      await expect(p1.getByText(/otro gerente|propia|no puedes aprobar/i).first()).toBeVisible({ timeout: 10_000 });
    }
  }
  const sigue = await como(request, g1, 'GET', `/admin/versiones-precios/${pendiente.id}`);
  expect(sigue.cuerpo.estado, sigue.texto).toBe('pendiente_aprobacion');

  // gerente2 aprueba desde su propia sesion.
  const p2 = await gestion(browser, g2);
  await ir(p2, /aprobaciones/i);
  const solicitud = p2.getByRole('row').filter({ hasText: /precio/i }).or(p2.getByRole('listitem').filter({ hasText: /precio/i })).first();
  await expect(solicitud).toBeVisible({ timeout: 15_000 });
  await solicitud.getByRole('button', { name: /aprobar/i }).click();
  const confirmar = p2.getByRole('dialog').getByRole('button', { name: /aprobar|confirmar/i });
  if (await confirmar.count()) await confirmar.first().click();
  await expect(p2.getByText(/aprobad/i).first()).toBeVisible({ timeout: 15_000 });

  await expect.poll(async () => String((await como(request, g2, 'GET', '/admin/versiones-precios')).cuerpo.vigente_id),
    { timeout: 15_000 }).toBe(String(pendiente.id));
  const aprobada = await como(request, g2, 'GET', `/admin/versiones-precios/${pendiente.id}`);
  expect(aprobada.cuerpo.estado).toBe('aprobada');
  await p1.context().close();
  await p2.context().close();
});
