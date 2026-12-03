// Capturas de la evidencia manual de observabilidad (T-052; pruebas/guiones/observabilidad.md).
//
//   cd pruebas/e2e && KC_TRAZA=<X-Traza-Id> node ../../guiones/capturas_observabilidad.mjs trazas
//   cd pruebas/e2e && node ../../guiones/capturas_observabilidad.mjs alertas
//   cd pruebas/e2e && node ../../guiones/capturas_observabilidad.mjs tableros
//
// Usa el Chromium de Playwright de pruebas/e2e. La clave de Grafana se lee de .env y solo viaja en la
// cabecera de autenticacion: nunca se escribe en una pagina ni en un archivo. Las capturas van a
// docs/evidencias/observabilidad/. Revisalas antes de guardarlas: no deben mostrar correos reales,
// tokens, cookies ni datos personales (el correo de las alertas es el inventado de la semilla).
import { createRequire } from 'node:module';
import { readFileSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const aqui = path.dirname(fileURLToPath(import.meta.url));
const raiz = path.resolve(aqui, '..');
const { chromium } = createRequire(path.join(raiz, 'pruebas/e2e/package.json'))('@playwright/test');

const salida = path.join(raiz, 'docs/evidencias/observabilidad');
mkdirSync(salida, { recursive: true });

const clave = readFileSync(path.join(raiz, '.env'), 'utf8').match(/^KC_GRAFANA_CLAVE=(.*)$/m)?.[1];
if (!clave) throw new Error('falta KC_GRAFANA_CLAVE en .env (make preparar)');

const GRAFANA = 'http://localhost:3000';
const PROMETHEUS = 'http://localhost:9090';
const CORREO = 'http://localhost:8025';
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

const navegador = await chromium.launch();
const contexto = await navegador.newContext({ viewport: { width: 1500, height: 1000 } });
const pagina = await contexto.newPage();

// Grafana no acepta la autenticacion basica en sus paginas: se entra por el formulario. La clave se
// escribe y se envia; ninguna captura se toma con el formulario a la vista.
async function iniciarSesion() {
  await pagina.goto(`${GRAFANA}/login`, { waitUntil: 'domcontentloaded' });
  await pagina.fill('input[name="user"]', 'admin');
  await pagina.fill('input[name="password"]', clave);
  await pagina.click('button[type="submit"]');
  await pagina.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 30000 });
}

// `recorte`: solo esa zona (la lista de Mailpit trae los correos de las demas pruebas: no se muestra).
async function captura(url, archivo, { esperar = 4000, alto = null, recorte = null } = {}) {
  await pagina.goto(url, { waitUntil: 'domcontentloaded' });
  await espera(esperar);
  await pagina.screenshot({
    path: path.join(salida, archivo),
    fullPage: alto === 'completa',
    ...(recorte ? { clip: recorte } : {}),
  });
  console.log('guardada', archivo);
}

const panelExplorar = (datasource, tipo, consulta, extra = {}) =>
  `${GRAFANA}/explore?schemaVersion=1&orgId=1&panes=` +
  encodeURIComponent(
    JSON.stringify({
      a: {
        datasource,
        queries: [{ refId: 'A', datasource: { type: tipo, uid: datasource }, ...consulta }],
        range: { from: 'now-3h', to: 'now' },
        ...extra,
      },
    }),
  );

const modo = process.argv[2];
if (modo !== 'correo') await iniciarSesion();

if (modo === 'trazas') {
  const traza = process.env.KC_TRAZA;
  if (!/^[0-9a-f]{32}$/.test(traza ?? '')) throw new Error('define KC_TRAZA con el X-Traza-Id (32 hex)');
  // La traza de una compra trae ~100 tramos (SQL, Redis, pasarela...): una ventana alta los muestra.
  await pagina.setViewportSize({ width: 1500, height: 4300 });
  await captura(
    panelExplorar('tempo', 'tempo', { queryType: 'traceql', query: traza }),
    'ope-01-1-traza.png',
    { esperar: 10000 },
  );
  await pagina.setViewportSize({ width: 2000, height: 1000 });
  // Solo los tramos de negocio y la peticion (la misma traza, por su id).
  const nombres = 'compra[.].*|pasarela[.].*|outbox[.].*|POST .*'; // TraceQL no admite \\. en una cadena
  await captura(
    panelExplorar('tempo', 'tempo', {
      queryType: 'traceql',
      tableType: 'spans',
      spss: 20,
      query: `{ trace:id = "${traza}" && name =~ "${nombres}" }`,
    }),
    'ope-01-1-tramos-de-negocio.png',
    { esperar: 9000 },
  );
  await pagina.setViewportSize({ width: 1500, height: 1000 });
  await captura(
    panelExplorar('loki', 'loki', { expr: `{service_name=~"kuntur-.*"} | trace_id = "${traza}"` }),
    'ope-01-1-registros.png',
    { esperar: 8000 },
  );
} else if (modo === 'alertas') {
  await captura(`${PROMETHEUS}/alerts`, 'ope-01-2-prometheus-alertas.png', { esperar: 3000 });
  await captura(`${GRAFANA}/alerting/list?view=list&search=${encodeURIComponent('state:firing')}`, 'ope-01-2-grafana-alertas.png', { esperar: 8000 });
  const id = process.env.KC_CORREO_ID;
  if (id) {
    // Una sola pagina de mensaje (no la lista, que trae los correos de las demas pruebas).
    await captura(`${CORREO}/view/${id}`, 'ope-01-2-correo-mailpit.png', {
      esperar: 3000,
      recorte: { x: 372, y: 0, width: 1128, height: 700 },
    });
  }
} else if (modo === 'tableros') {
  // Grafana pinta los paneles que caben en la ventana: una ventana alta, no fullPage.
  await pagina.setViewportSize({ width: 1500, height: 2400 });
  for (const uid of ['compra', 'preventa', 'salud', 'ingreso', 'slo']) {
    await captura(`${GRAFANA}/d/kuntur-${uid}?orgId=1&from=now-30m&to=now&kiosk`, `tablero-${uid}.png`, {
      esperar: 12000,
    });
  }
} else {
  throw new Error('uso: node capturas_observabilidad.mjs trazas | alertas | tableros');
}

await navegador.close();
