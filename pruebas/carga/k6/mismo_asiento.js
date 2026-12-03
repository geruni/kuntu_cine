// Prueba 4.3 de V01: mismo asiento (CA-RNF-FIA-01-1, RN-09, CB-01).
//
//   k6 run -e KC_CLAVE_PRUEBA=... pruebas/carga/k6/mismo_asiento.js
//   (mejor: pruebas/carga/mismo_asiento.sh, que reinicia, corre y revisa invariantes y registros)
//
// 1 000 usuarios con pase esperan una barrera y envian A LA VEZ `POST /apartados` por la misma
// butaca de `fn_normal`. 20 repeticiones con butacas distintas y, despues, 3 rondas de la
// variante (3 butacas que se solapan, cada usuario en un orden distinto).
//
// Preparacion de cada repeticion (V01 §4.3): la butaca es el primer asiento de un segmento de
// una fila sin asientos ocupados, y el ganador cancela su apartado al terminar la ronda, asi
// nadie llega a la siguiente con un apartado activo. La sala regular tiene 10 filas: las
// repeticiones 0 a 9 usan el asiento 1 de las filas A a J y las 10 a 19 el asiento 12 (primero
// del tercer segmento) de las mismas filas, que vuelven a estar vacias (duda 115).
//
// Variante: V01 §4.3 dice "las 3 primeras de una fila vacia", pero en la sala regular el primer
// segmento tiene 4 butacas (V03 §3: 4 + 7 + 4) y apartar 1 a 3 deja la 4 aislada: quien bloquea
// las tres recibe `422 ASIENTO_AISLADO` (regla 5, despues del bloqueo, E09 §4.1) y la ronda nunca
// tiene ganador (duda 395). Se usan las 3 primeras del segmento central (5, 6 y 7), que dejan 4
// libres a su derecha y el pasillo a su izquierda. El criterio de la variante es "a lo sumo 1
// ganador por butaca" (V01 §4.3): con ordenes distintos dos transacciones pueden quedarse cada una
// con parte de las butacas (SKIP LOCKED) y ninguna gana, lo que es correcto.
//
// La barrera es una hora comun: cada VU duerme hasta `t0 + ronda * PERIODO`. Cada VU manda su
// propio `X-KC-Origen-Simulado`: hay que correrla con `docker-compose.carga.yml` (V01 §4), si no
// el limite por origen (E11 §2.2) responde 429 a casi todos.
//
// Con `-e KC_CAOS=1` (V01 §5, "matar api-1 en el instante de mayor concurrencia") los umbrales
// solo exigen "a lo sumo 1 ganador" por ronda; el envoltorio mata `api-1` en la ronda 5.
import http from 'k6/http';
import exec from 'k6/execution';
import { sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const BASE = __ENV.KC_URL_PUBLICA || 'https://localhost:8443';
const API = `${BASE}/api/v1`;
const PRUEBA = `${BASE}/api/prueba`;
const CLAVE = __ENV.KC_CLAVE_PRUEBA;
const VUS = Number(__ENV.KC_VUS || 1000);
const REPETICIONES = 20;
const VARIANTE = 3;
const PERIODO_MS = Number(__ENV.KC_PERIODO_MS || 8000); // > 6 s: 10 apartados/min por cuenta (E09 §13)
const CAOS = __ENV.KC_CAOS === '1';
const FILAS = 'ABCDEFGHIJ'.split('');

const ganadores = new Counter('ganadores');
const noDisponible = new Counter('no_disponible');
const errores5xx = new Counter('errores_5xx');
const otros = new Counter('otras_respuestas');
const apartarMs = new Trend('apartar_ms', true);

const umbrales = {
  apartar_ms: ['p(99)<1000'],
  otras_respuestas: CAOS ? [] : ['count==0'],
  errores_5xx: CAOS ? [] : ['count==0'],
};
for (let r = 0; r < REPETICIONES + VARIANTE; r++) {
  umbrales[`ganadores{ronda:${r}}`] = [CAOS || r >= REPETICIONES ? 'count<=1' : 'count==1'];
  if (!CAOS && r < REPETICIONES) umbrales[`no_disponible{ronda:${r}}`] = [`count==${VUS - 1}`];
}

export const options = {
  insecureSkipTLSVerify: true,
  setupTimeout: '300s',
  scenarios: {
    mismo_asiento: {
      executor: 'per-vu-iterations', vus: VUS, iterations: REPETICIONES + VARIANTE,
      maxDuration: `${Math.ceil(((REPETICIONES + VARIANTE) * PERIODO_MS) / 1000) + 180}s`,
    },
  },
  thresholds: umbrales,
  summaryTrendStats: ['p(50)', 'p(95)', 'p(99)', 'max'],
};

function limpiar(valor, nombre) {
  const v = (valor || '').startsWith(`${nombre}=`) ? valor.slice(nombre.length + 1) : (valor || '');
  return v.split(';')[0];
}

function apoyo(metodo, ruta, cuerpo) {
  const r = http.request(metodo, `${PRUEBA}${ruta}`, cuerpo ? JSON.stringify(cuerpo) : null, {
    headers: { 'X-KC-Clave-Prueba': CLAVE, 'Content-Type': 'application/json' }, timeout: '300s',
  });
  if (r.status >= 300) throw new Error(`${metodo} /api/prueba${ruta} -> ${r.status} ${r.body}`);
  return r.json();
}

export function setup() {
  if (!CLAVE) throw new Error('falta -e KC_CLAVE_PRUEBA');
  const semilla = apoyo('GET', '/semilla');
  const f = semilla.funciones;
  const fid = String(Array.isArray(f) ? f.find((x) => x.alias === 'fn_normal').id : (f.fn_normal.id || f.fn_normal));
  const detalle = http.get(`${API}/funciones/${fid}`).json();
  const sesiones = apoyo('POST', '/sesiones', { cantidad: VUS, prefijo: `k6asiento${Date.now()}` }).items;
  apoyo('POST', '/pases', { ambito: detalle.ambito_fila || 'general', cuenta_ids: sesiones.map((s) => s.cuenta_id) });
  const uno = sesiones[0];
  const mapa = http.get(`${API}/funciones/${fid}/mapa`, {
    headers: { Cookie: `kc_sesion=${limpiar(uno.cookie_sesion, 'kc_sesion')}` },
  }).json();
  const ids = {};
  for (const a of mapa.asientos) {
    if (a.estado !== 'libre') throw new Error(`fn_normal no esta vacia: ${a.etiqueta} ${a.estado}`);
    ids[a.etiqueta] = a.id || a.asiento_id;
  }
  const rondas = [];
  for (let r = 0; r < REPETICIONES; r++) rondas.push([ids[`${FILAS[r % 10]}-${r < 10 ? 1 : 12}`]]);
  // Variante: las 3 primeras del segmento central de una fila vacia (A, B, C), en un orden
  // distinto por usuario (ver la cabecera: con 1 a 3 la 4 queda aislada).
  for (let r = 0; r < VARIANTE; r++) rondas.push(['5', '6', '7'].map((n) => ids[`${FILAS[r]}-${n}`]));
  if (rondas.some((ronda) => ronda.some((id) => !id))) throw new Error('fn_normal no tiene la sala regular de V03 §3');
  const t0 = Date.now() + 15000;
  return {
    fid, rondas, t0,
    sesiones: sesiones.map((s) => ({ c: limpiar(s.cookie_sesion, 'kc_sesion'), x: limpiar(s.csrf, 'kc_csrf') })),
  };
}

const PERMUTACIONES = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]];

export default function (d) {
  const vu = exec.vu.idInTest - 1;
  const ronda = exec.vu.iterationInScenario;
  const s = d.sesiones[vu % d.sesiones.length];
  const cab = {
    'Content-Type': 'application/json', Origin: BASE, Cookie: `kc_sesion=${s.c}; kc_csrf=${s.x}`,
    'X-KC-CSRF': s.x, 'X-KC-Origen-Simulado': `k6-${vu}`,
  };
  let asientos = d.rondas[ronda];
  if (asientos.length === 3) asientos = PERMUTACIONES[vu % 6].map((i) => asientos[i]);
  const espera = (d.t0 + ronda * PERIODO_MS - Date.now()) / 1000;
  if (espera > 0) sleep(espera);
  const r = http.post(`${API}/apartados`, JSON.stringify({ funcion_id: d.fid, asiento_ids: asientos }),
    { headers: cab, tags: { ronda: String(ronda) }, timeout: '30s' });
  const etiquetas = { ronda: String(ronda) };
  apartarMs.add(r.timings.duration, etiquetas);
  let codigo = '';
  try { codigo = r.json('codigo') || ''; } catch (_) { codigo = ''; }
  if (r.status === 201) {
    ganadores.add(1, etiquetas);
    // Cancelar a mitad del periodo, cuando todos ya recibieron su respuesta (V01 §4.3 (2)).
    const hasta = (d.t0 + ronda * PERIODO_MS + PERIODO_MS / 2 - Date.now()) / 1000;
    if (hasta > 0) sleep(hasta);
    const id = r.json('id') || r.json('apartado.id');
    http.del(`${API}/apartados/${id}`, null, { headers: cab, tags: { ronda: String(ronda), nombre: 'cancelar' } });
  } else if (r.status === 409 && codigo === 'ASIENTO_NO_DISPONIBLE') {
    noDisponible.add(1, etiquetas);
  } else if (r.status >= 500 || r.status === 0) {
    errores5xx.add(1, etiquetas);
  } else {
    otros.add(1, { ...etiquetas, estado: String(r.status), codigo });
  }
}

export function handleSummary(datos) {
  const salida = __ENV.KC_SALIDA || '.';
  // `setup_data` trae las cookies de sesion y el CSRF de las 1 000 cuentas: no se registran
  // (CLAUDE.md, E10). Queda solo cuantas sesiones hubo (duda 397).
  if (datos.setup_data) {
    const n = (datos.setup_data.sesiones || []).length;
    datos.setup_data = { fid: datos.setup_data.fid, rondas: datos.setup_data.rondas, sesiones: n };
  }
  return { [`${salida}/k6-resumen.json`]: JSON.stringify(datos, null, 2), stdout: '\n' };
}
