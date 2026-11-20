// Cliente HTTP tipado (E03 §10). Las rutas, sus parametros y los cuerpos de entrada salen de
// esquema.d.ts, generado de docs/api/openapi.json; las respuestas, de la tabla Respuestas de
// tipos.ts (duda 61). Una operacion sin fila en esa tabla devuelve `unknown`.
import type { paths } from './esquema'
import type { Respuestas } from './tipos'

type Metodo = 'get' | 'post' | 'put' | 'patch' | 'delete'
export type Ruta = keyof paths
type RutasCon<M extends Metodo> = { [R in Ruta]: paths[R][M] extends undefined | never ? never : R }[Ruta]
type Operacion<R extends Ruta, M extends Metodo> = NonNullable<paths[R][M]>

type Parametros<O> = O extends { parameters: infer P } ? P : never
type EnRuta<O> = Parametros<O> extends { path: infer X } ? X : never
type EnConsulta<O> = Parametros<O> extends { query?: infer X } ? X : never
type CuerpoDe<O> = O extends { requestBody: { content: { 'application/json': infer B } } }
  ? B
  : O extends { requestBody?: { content: { 'application/json': infer B } } }
    ? B | undefined
    : never

export interface Opciones<O> {
  ruta?: EnRuta<O> extends never ? never : EnRuta<O>
  consulta?: EnConsulta<O> extends never ? never : EnConsulta<O>
  cuerpo?: CuerpoDe<O>
  senal?: AbortSignal
  /** Cabeceras propias de la operación, p. ej. `Idempotency-Key` del pago (E07 §6.3). */
  cabeceras?: Record<string, string>
}

/** Error de negocio en problem+json. Solo se compara `codigo` (E07 §2). */
export class ErrorApi extends Error {
  readonly estado: number
  readonly codigo: string
  readonly trazaId: string | null
  readonly datos: Record<string, unknown>
  /** Segundos de `Retry-After` (`503` sin Redis, E09 §6.6; `429`, E07 §1), si vino. */
  readonly reintentarSeg: number | null

  constructor(
    estado: number,
    codigo: string,
    trazaId: string | null,
    datos: Record<string, unknown>,
    reintentarSeg: number | null = null,
  ) {
    super(codigo)
    this.name = 'ErrorApi'
    this.estado = estado
    this.codigo = codigo
    this.trazaId = trazaId
    this.datos = datos
    this.reintentarSeg = reintentarSeg
  }
}

/** No hubo respuesta: sin red o el servidor no contesto. No es un codigo de E02 §11. */
export class SinConexion extends Error {
  constructor() {
    super('sin_conexion')
    this.name = 'SinConexion'
  }
}

export function leerCookie(nombre: string): string | null {
  if (typeof document === 'undefined') return null
  for (const parte of document.cookie.split(';')) {
    const [clave, ...valor] = parte.trim().split('=')
    if (clave === nombre) return decodeURIComponent(valor.join('='))
  }
  return null
}

export function armarUrl(plantilla: string, ruta?: unknown, consulta?: unknown): string {
  const valoresRuta = (ruta ?? {}) as Record<string, string | number>
  const camino = plantilla.replace(/\{(\w+)\}/g, (_, clave: string) => {
    const valor = valoresRuta[clave]
    if (valor === undefined) throw new Error(`falta el parametro de ruta ${clave}`)
    return encodeURIComponent(String(valor))
  })
  const params = new URLSearchParams()
  for (const [clave, valor] of Object.entries((consulta ?? {}) as Record<string, unknown>)) {
    if (valor === undefined || valor === null || valor === '') continue
    for (const v of Array.isArray(valor) ? valor : [valor]) params.append(clave, String(v))
  }
  const texto = params.toString()
  return texto ? `${camino}?${texto}` : camino
}

async function leerProblema(r: Response): Promise<ErrorApi> {
  let cuerpo: Record<string, unknown> = {}
  try {
    cuerpo = (await r.json()) as Record<string, unknown>
  } catch {
    // Sin cuerpo JSON (p. ej. un 502 del proxy): se trata como error interno.
  }
  const codigo = typeof cuerpo.codigo === 'string' ? cuerpo.codigo : 'ERROR_INTERNO'
  const traza = typeof cuerpo.traza_id === 'string' ? cuerpo.traza_id : r.headers.get('X-Traza-Id')
  const datos = (cuerpo.datos ?? {}) as Record<string, unknown>
  return new ErrorApi(r.status, codigo, traza, datos, segundosDeReintento(r.headers.get('Retry-After')))
}

/** `Retry-After` en segundos (RFC 9110: también puede ser una fecha HTTP). */
export function segundosDeReintento(valor: string | null, ahoraMs = Date.now()): number | null {
  if (!valor) return null
  const texto = valor.trim()
  if (/^\d+$/.test(texto)) return Number(texto)
  const fecha = Date.parse(texto)
  return Number.isNaN(fecha) ? null : Math.max(0, Math.ceil((fecha - ahoraMs) / 1000))
}

async function pedir<T>(metodo: Metodo, plantilla: string, op: Opciones<unknown>): Promise<T> {
  const cabeceras: Record<string, string> = { ...op.cabeceras, Accept: 'application/json' }
  if (metodo !== 'get') {
    // E10 §2.3: toda peticion que modifica copia kc_csrf en X-KC-CSRF. Origin lo pone el navegador.
    const csrf = leerCookie('kc_csrf')
    if (csrf) cabeceras['X-KC-CSRF'] = csrf
  }
  let cuerpo: string | undefined
  if (op.cuerpo !== undefined) {
    cabeceras['Content-Type'] = 'application/json'
    cuerpo = JSON.stringify(op.cuerpo)
  }
  let r: Response
  try {
    r = await fetch(armarUrl(plantilla, op.ruta, op.consulta), {
      method: metodo.toUpperCase(),
      headers: cabeceras,
      body: cuerpo,
      credentials: 'same-origin',
      signal: op.senal,
    })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new SinConexion()
  }
  if (!r.ok) throw await leerProblema(r)
  if (r.status === 204 || r.status === 202) {
    const texto = await r.text()
    return (texto ? JSON.parse(texto) : undefined) as T
  }
  return (await r.json()) as T
}

/**
 * Un archivo de la API (CSV de reportes, descarga de datos): el contenido y el nombre que sugiere
 * `Content-Disposition`. Los errores llegan como problem+json, igual que en `api`.
 */
export async function pedirArchivo<R extends RutasCon<'get'>>(
  ruta: R,
  op: Opciones<Operacion<R, 'get'>> = {},
): Promise<{ contenido: Blob; nombre: string | null }> {
  let r: Response
  try {
    r = await fetch(armarUrl(ruta, op.ruta, op.consulta), { credentials: 'same-origin', signal: op.senal })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e
    throw new SinConexion()
  }
  if (!r.ok) throw await leerProblema(r)
  return { contenido: await r.blob(), nombre: nombreDeArchivo(r.headers.get('Content-Disposition')) }
}

/** `attachment; filename="kuntur-mis-datos-2026-11-20.json"` → el nombre, sin rutas. */
export function nombreDeArchivo(cabecera: string | null): string | null {
  if (!cabecera) return null
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cabecera)
  if (!m?.[1]) return null
  let nombre = m[1]
  try {
    nombre = decodeURIComponent(nombre)
  } catch {
    // Se deja como vino.
  }
  const limpio = nombre.split(/[\\/]/).pop()?.trim() ?? ''
  return limpio || null
}

type Respuesta<M extends Metodo, R extends Ruta> = `${Uppercase<M>} ${R}` extends keyof Respuestas
  ? Respuestas[`${Uppercase<M>} ${R}`]
  : unknown

export const api = {
  get: <R extends RutasCon<'get'>>(ruta: R, op: Opciones<Operacion<R, 'get'>> = {}) =>
    pedir<Respuesta<'get', R>>('get', ruta, op as Opciones<unknown>),
  post: <R extends RutasCon<'post'>>(ruta: R, op: Opciones<Operacion<R, 'post'>> = {}) =>
    pedir<Respuesta<'post', R>>('post', ruta, op as Opciones<unknown>),
  put: <R extends RutasCon<'put'>>(ruta: R, op: Opciones<Operacion<R, 'put'>> = {}) =>
    pedir<Respuesta<'put', R>>('put', ruta, op as Opciones<unknown>),
  patch: <R extends RutasCon<'patch'>>(ruta: R, op: Opciones<Operacion<R, 'patch'>> = {}) =>
    pedir<Respuesta<'patch', R>>('patch', ruta, op as Opciones<unknown>),
  delete: <R extends RutasCon<'delete'>>(ruta: R, op: Opciones<Operacion<R, 'delete'>> = {}) =>
    pedir<Respuesta<'delete', R>>('delete', ruta, op as Opciones<unknown>),
}
