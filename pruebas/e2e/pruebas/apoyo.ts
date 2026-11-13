// Apoyo de las pruebas E2E: API de apoyo a pruebas (V03 §2) y registro por API.
import { readFileSync, existsSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { APIRequestContext } from '@playwright/test';

const aqui = dirname(fileURLToPath(import.meta.url));
const raiz = resolve(aqui, '..', '..', '..');

export const API = '/api/v1';
export const PRUEBA = '/api/prueba';

export function clavePrueba(): string {
  if (process.env.KC_CLAVE_PRUEBA) return process.env.KC_CLAVE_PRUEBA;
  const env = resolve(raiz, '.env');
  if (existsSync(env)) {
    for (const linea of readFileSync(env, 'utf-8').split('\n')) {
      if (linea.startsWith('KC_CLAVE_PRUEBA=')) return linea.split('=', 2)[1].trim();
    }
  }
  throw new Error('Defina KC_CLAVE_PRUEBA o ejecute make preparar');
}

const cabeceraPrueba = () => ({ 'X-KC-Clave-Prueba': clavePrueba() });

export async function prueba<T = any>(
  req: APIRequestContext,
  metodo: 'GET' | 'POST' | 'DELETE',
  ruta: string,
  datos?: unknown,
): Promise<T> {
  const r = await req.fetch(`${PRUEBA}${ruta}`, { method: metodo, data: datos, headers: cabeceraPrueba() });
  if (!r.ok()) throw new Error(`${metodo} ${PRUEBA}${ruta} -> ${r.status()} ${await r.text()}`);
  const texto = await r.text();
  return (texto ? JSON.parse(texto) : {}) as T;
}

export async function reinicio(req: APIRequestContext, escenario = 'base') {
  return prueba(req, 'POST', '/reinicio', { escenario });
}

function id(valor: any): string {
  if (typeof valor === 'string') return valor;
  return String(valor?.id ?? valor?.funcion_id ?? valor?.pelicula_id);
}

function buscar(coleccion: any, alias: string): any {
  if (Array.isArray(coleccion)) {
    return coleccion.find((e) => [e.alias, e.codigo, e.correo].includes(alias));
  }
  return coleccion?.[alias];
}

export async function semilla(req: APIRequestContext) {
  const s = await prueba<any>(req, 'GET', '/semilla');
  return {
    crudo: s,
    funcion: (alias: string) => id(buscar(s.funciones, alias)),
    pelicula: (alias: string) => id(buscar(s.peliculas, alias)),
  };
}

export async function ultimoCodigo(req: APIRequestContext, correo: string): Promise<string> {
  const limite = Date.now() + 30_000;
  while (Date.now() < limite) {
    const r = await req.get(`${PRUEBA}/codigos-acceso?correo=${encodeURIComponent(correo)}`, {
      headers: cabeceraPrueba(),
    });
    if (r.ok()) {
      const texto = await r.text();
      try {
        const c = JSON.parse(texto);
        if (typeof c?.codigo === 'string') return c.codigo;
      } catch { /* forma no fijada en V03: se busca el numero */ }
      const m = texto.match(/\b\d{6}\b/);
      if (m) return m[0];
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error(`sin codigo de acceso para ${correo}`);
}

export function cabecerasModificar(csrf?: string): Record<string, string> {
  const base = process.env.KC_URL_PUBLICA ?? 'https://localhost:8443';
  return csrf ? { Origin: base, 'X-KC-CSRF': csrf } : { Origin: base };
}

/** Registro por codigo usando el contexto del navegador: las cookies quedan en el contexto. */
export async function registrarPorApi(req: APIRequestContext, correo: string): Promise<any> {
  const h = cabecerasModificar();
  let r = await req.post(`${API}/autenticacion/codigos`, { data: { correo }, headers: h });
  if (r.status() !== 202) throw new Error(`codigos -> ${r.status()}`);
  const codigo = await ultimoCodigo(req, correo);
  r = await req.post(`${API}/autenticacion/sesiones`, { data: { correo, codigo }, headers: h });
  const sesion = await r.json();
  const terminos = (await (await req.get(`${API}/documentos-legales/terminos`)).json()).version;
  const privacidad = (await (await req.get(`${API}/documentos-legales/privacidad`)).json()).version;
  r = await req.post(`${API}/cuentas`, {
    headers: h,
    data: {
      token_registro: sesion.token_registro,
      nombre: 'Persona E2E',
      declara_mayor_edad: true,
      consentimientos: { terminos, privacidad, marketing: false },
    },
  });
  if (r.status() !== 201) throw new Error(`cuentas -> ${r.status()} ${await r.text()}`);
  const cuerpo = await r.json();
  return cuerpo.cuenta ?? cuerpo;
}
