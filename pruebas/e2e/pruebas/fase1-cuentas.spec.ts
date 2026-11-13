// Fase 1: T-014 (extremo a extremo "registrarse e ingresar con codigo") y
// T-015 (CA-RF-CLI-17-4, llave de acceso con autenticador virtual de Chromium).
//
// E12 no fija la ruta ni los nombres de los controles de la pantalla de ingreso:
// se buscan por nombre accesible con expresiones amplias. Las casillas del
// registro si tienen su texto en E12 §11.
import { test, expect, type Page } from '@playwright/test';
import { API, cabecerasModificar, reinicio, registrarPorApi, ultimoCodigo } from './apoyo';

const correoNuevo = (p: string) => `${p}-${Date.now().toString(36)}@prueba.kuntur`;

async function pedirYEscribirCodigo(page: Page, correo: string) {
  await page.getByLabel(/correo/i).fill(correo);
  await page.getByRole('button', { name: /c[oó]digo|continuar|enviar/i }).first().click();
  const codigo = await ultimoCodigo(page.request, correo);
  await page.getByLabel(/c[oó]digo/i).fill(codigo);
  await page.getByRole('button', { name: /ingresar|verificar|continuar|entrar/i }).first().click();
}

async function irAIngresar(page: Page) {
  await page.goto('/');
  await page.getByRole('link', { name: /ingresar|iniciar sesi[oó]n|mi cuenta/i })
    .or(page.getByRole('button', { name: /ingresar|iniciar sesi[oó]n/i }))
    .first().click();
}

test('T-014 registrarse e ingresar con codigo (extremo a extremo)', async ({ browser, request }) => {
  await reinicio(request, 'base');
  const correo = correoNuevo('e2e-registro');

  const ctx1 = await browser.newContext();
  const page = await ctx1.newPage();
  await irAIngresar(page);
  await pedirYEscribirCodigo(page, correo);
  // Registro (E12 §11): casillas separadas, sin marcar por defecto.
  await page.getByLabel(/nombre/i).fill('Persona E2E');
  const terminos = page.getByLabel(/acepto los t[eé]rminos/i);
  const privacidad = page.getByLabel(/acepto la pol[ií]tica de privacidad/i);
  const mayor = page.getByLabel(/soy mayor de 18/i);
  await expect(terminos).not.toBeChecked();
  await expect(privacidad).not.toBeChecked();
  await terminos.check();
  await privacidad.check();
  await mayor.check();
  await page.getByRole('button', { name: /crear|registr|continuar/i }).first().click();
  await expect.poll(async () => (await page.request.get(`${API}/yo`)).status(), { timeout: 10_000 }).toBe(200);
  await ctx1.close();

  const ctx2 = await browser.newContext();
  const page2 = await ctx2.newPage();
  await irAIngresar(page2);
  await pedirYEscribirCodigo(page2, correo);
  await expect.poll(async () => (await page2.request.get(`${API}/yo`)).status(), { timeout: 10_000 }).toBe(200);
  const yo = await (await page2.request.get(`${API}/yo`)).json();
  expect((yo.cuenta ?? yo).correo).toBe(correo);
  await ctx2.close();
});

test('CA-RF-CLI-17-4 registrar una llave de acceso y volver a entrar con ella, sin codigo', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'El autenticador virtual es de Chromium (CDP)');
  await reinicio(page.request, 'base');
  const correo = correoNuevo('e2e-passkey');
  const cuenta = await registrarPorApi(page.request, correo);
  await page.goto('/');

  const cdp = await page.context().newCDPSession(page);
  await cdp.send('WebAuthn.enable');
  await cdp.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true,
      hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true,
    },
  });

  // E07 §3 no fija la forma JSON de "respuesta del autenticador": se usa la
  // serializacion estandar de WebAuthn (PublicKeyCredential.toJSON, base64url).
  const registro = await page.evaluate(async ({ API, h }) => {
    const b64 = (b: ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(b)))
      .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    const bin = (s: string) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
    const csrf = document.cookie.split('; ').find((c) => c.startsWith('kc_csrf='))?.split('=')[1] ?? '';
    const cab = { ...h, 'X-KC-CSRF': csrf, 'Content-Type': 'application/json' };
    let r = await fetch(`${API}/autenticacion/passkeys/registro/opciones`, { method: 'POST', headers: cab, body: '{}' });
    if (!r.ok) return { paso: 'opciones', status: r.status, texto: await r.text() };
    const o = await r.json();
    const pk = o.publicKey ?? o;
    pk.challenge = bin(pk.challenge);
    pk.user = { ...pk.user, id: bin(pk.user.id) };
    pk.excludeCredentials = (pk.excludeCredentials ?? []).map((c: any) => ({ ...c, id: bin(c.id) }));
    const cred = (await navigator.credentials.create({ publicKey: pk })) as PublicKeyCredential;
    const resp = cred.response as AuthenticatorAttestationResponse;
    const cuerpo = {
      id: cred.id, rawId: b64(cred.rawId), type: cred.type,
      response: {
        clientDataJSON: b64(resp.clientDataJSON),
        attestationObject: b64(resp.attestationObject),
        transports: resp.getTransports?.() ?? [],
      },
      clientExtensionResults: cred.getClientExtensionResults(),
      nombre: 'Llave de prueba',
    };
    r = await fetch(`${API}/autenticacion/passkeys/registro`, { method: 'POST', headers: cab, body: JSON.stringify(cuerpo) });
    return { paso: 'registro', status: r.status, texto: await r.text() };
  }, { API, h: cabecerasModificar() });
  expect(registro.status, JSON.stringify(registro)).toBe(201);

  const lista = await page.request.get(`${API}/yo/passkeys`);
  expect(lista.ok()).toBeTruthy();

  // Cerrar sesion y olvidar las cookies: volver a entrar solo con la llave.
  const csrf = (await page.context().cookies()).find((c) => c.name === 'kc_csrf')?.value;
  expect((await page.request.delete(`${API}/autenticacion/sesiones/actual`, { headers: cabecerasModificar(csrf) })).status()).toBe(204);
  await page.context().clearCookies();
  expect((await page.request.get(`${API}/yo`)).status()).toBe(401);

  const acceso = await page.evaluate(async ({ API, h }) => {
    const b64 = (b: ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(b)))
      .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    const bin = (s: string) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
    const cab = { ...h, 'Content-Type': 'application/json' };
    let r = await fetch(`${API}/autenticacion/passkeys/acceso/opciones`, { method: 'POST', headers: cab, body: '{}' });
    if (!r.ok) return { paso: 'opciones', status: r.status, texto: await r.text() };
    const o = await r.json();
    const pk = o.publicKey ?? o;
    pk.challenge = bin(pk.challenge);
    pk.allowCredentials = (pk.allowCredentials ?? []).map((c: any) => ({ ...c, id: bin(c.id) }));
    const cred = (await navigator.credentials.get({ publicKey: pk })) as PublicKeyCredential;
    const resp = cred.response as AuthenticatorAssertionResponse;
    const cuerpo = {
      id: cred.id, rawId: b64(cred.rawId), type: cred.type,
      response: {
        clientDataJSON: b64(resp.clientDataJSON),
        authenticatorData: b64(resp.authenticatorData),
        signature: b64(resp.signature),
        userHandle: resp.userHandle ? b64(resp.userHandle) : null,
      },
      clientExtensionResults: cred.getClientExtensionResults(),
    };
    r = await fetch(`${API}/autenticacion/passkeys/acceso`, { method: 'POST', headers: cab, body: JSON.stringify(cuerpo) });
    return { paso: 'acceso', status: r.status, texto: await r.text() };
  }, { API, h: cabecerasModificar() });
  expect(acceso.status, JSON.stringify(acceso)).toBe(200);

  const yo = await page.request.get(`${API}/yo`);
  expect(yo.status()).toBe(200);
  const datos = await yo.json();
  expect((datos.cuenta ?? datos).id).toBe(cuenta.id);
  expect((datos.cuenta ?? datos).tiene_passkey).toBe(true);
});
