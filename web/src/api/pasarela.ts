// Tokenización directa en la pasarela (E08 §5.1). La llama el navegador con la clave pública:
// el servidor de Kuntur nunca ve el número de tarjeta ni el código de Yape, solo el token.
// Nada de lo que entra o sale de aquí se registra en consola.

/** El simulador se sirve en el mismo origen (connect-src 'self', E10 §8). */
export const URL_TOKENS = '/simulador/pasarela/v1/tokens'

export type DatosTarjeta = { medio: 'tarjeta'; numero: string; vencimiento: string; cvv: string; titular: string }
export type DatosYape = { medio: 'yape'; celular: string; codigo: string }
export type DatosPago = DatosTarjeta | DatosYape

export interface Token {
  token: string
  medio: 'tarjeta' | 'yape'
  vence_en: string
  ultimos4?: string
}

/** La pasarela respondió que los datos no sirven (4xx): hay que corregirlos. */
export class DatosRechazados extends Error {
  constructor() {
    super('datos_rechazados')
    this.name = 'DatosRechazados'
  }
}

/** La pasarela no respondió (red o 5xx): no se cobró nada, se puede reintentar. */
export class PasarelaSinRespuesta extends Error {
  constructor() {
    super('pasarela_sin_respuesta')
    this.name = 'PasarelaSinRespuesta'
  }
}

export async function tokenizar(
  datos: DatosPago,
  opciones: { clave?: string; url?: string; fetch?: typeof fetch } = {},
): Promise<Token> {
  const pedir = opciones.fetch ?? fetch
  let r: Response
  try {
    r = await pedir(opciones.url ?? URL_TOKENS, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        Authorization: `Bearer ${opciones.clave ?? __KC_PASARELA_CLAVE_PUBLICA__}`,
      },
      body: JSON.stringify(datos),
      // La pasarela no necesita las cookies de Kuntur.
      credentials: 'omit',
      cache: 'no-store',
    })
  } catch {
    throw new PasarelaSinRespuesta()
  }
  // 401/403: la clave pública no sirve; es un problema de configuración, no de los datos.
  if (r.status === 401 || r.status === 403) throw new PasarelaSinRespuesta()
  if (r.status >= 400 && r.status < 500) throw new DatosRechazados()
  if (!r.ok) throw new PasarelaSinRespuesta()
  const cuerpo = (await r.json()) as Token
  if (typeof cuerpo.token !== 'string') throw new PasarelaSinRespuesta()
  return cuerpo
}
