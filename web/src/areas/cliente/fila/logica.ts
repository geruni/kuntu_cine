// Lógica de la sala de espera (T-038), sin React ni red: las reglas del cliente de E07 §5 al pie de
// la letra, el reintento silencioso (E09 §6.6) y qué anunciar a los lectores de pantalla (E12 §5).
// El azar entra por parámetro para poder probarlo con semilla.
import { ErrorApi, SinConexion } from '../../../api/cliente'
import type { EstadoFila, TurnoFila } from '../../../api/tipos'

export type Aleatorio = () => number

/** Regla 4: si `turnos/mio` aún responde `antes_de_apertura`, se reintenta a los 2 s. */
export const REINTENTO_APERTURA_MS = 2000
/** Regla 4: espera aleatoria de 0 a 10 s al llegar `abre_en`, para no llegar todos a la vez. */
export const DISPERSION_APERTURA_MS = 10_000
/** Sin red o sin `Retry-After`: lo mismo que pide el servidor sin Redis (E09 §6.6). */
export const REINTENTO_POR_OMISION_MS = 5000
/** Los lectores de pantalla oyen la posición a lo sumo cada 30 s (o cuando cambia el estado). */
export const ANUNCIO_CADA_MS = 30_000

/** PRNG pequeño y determinista (mulberry32), para las pruebas con semilla. */
export function conSemilla(semilla: number): Aleatorio {
  let a = semilla >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Regla 1: `posicion = max(0, ordinal − admitidos_hasta)`. */
export function posicion(ordinal: number, admitidosHasta: number): number {
  return Math.max(0, ordinal - admitidosHasta)
}

/** Regla 1: `espera = posicion / ritmo × 60` (s). Sin ritmo no hay estimación. */
export function esperaEstimadaSeg(pos: number, ritmoPorMin: number): number | null {
  if (!(ritmoPorMin > 0)) return null
  return (pos / ritmoPorMin) * 60
}

/** Espera en palabras, siempre con número y unidad: "unos 40 s", "unos 3 min", "cerca de 1 h 5 min". */
export function textoEspera(segundos: number | null): string {
  if (segundos === null) return 'sin estimar por ahora'
  if (segundos < 10) return 'menos de 10 s'
  if (segundos < 60) return `unos ${Math.ceil(segundos / 10) * 10} s`
  const min = Math.round(segundos / 60)
  if (min < 60) return `unos ${min} min`
  const h = Math.floor(min / 60)
  const resto = min % 60
  return `cerca de ${h} h${resto > 0 ? ` ${resto} min` : ''}`
}

/** Regla 2: cada `sondeo_seg` ± 1 s, con aleatoriedad (nunca menos de 1 s). */
export function intervaloSondeoMs(sondeoSeg: number, aleatorio: Aleatorio): number {
  const base = sondeoSeg > 0 ? sondeoSeg : 6
  return Math.max(1000, Math.round((base + (aleatorio() * 2 - 1)) * 1000))
}

/** Regla 4: instante (hora del servidor) para llamar `turnos/mio` tras la apertura. */
export function objetivoApertura(abreEn: string | null, ahoraMs: number, aleatorio: Aleatorio): number {
  const abre = abreEn ? Date.parse(abreEn) : Number.NaN
  const desde = Number.isNaN(abre) ? ahoraMs : Math.max(abre, ahoraMs)
  return desde + Math.round(aleatorio() * DISPERSION_APERTURA_MS)
}

/** Diferencia entre la hora del servidor (`generado_en`) y la del dispositivo, en ms. */
export function desfaseServidor(generadoEn: string, recibidoMs: number): number {
  const g = Date.parse(generadoEn)
  return Number.isNaN(g) ? 0 : g - recibidoMs
}

/**
 * Reintento silencioso: sin red, un `5xx` (Redis caído responde `503` + `Retry-After`, E09 §6.6;
 * un `502` del proxy no trae cuerpo) o un `429`. Devuelve cuánto esperar, o `null` si el error es
 * de verdad y hay que mostrarlo.
 */
export function reintentoMs(e: unknown): number | null {
  if (e instanceof SinConexion) return REINTENTO_POR_OMISION_MS
  if (e instanceof ErrorApi && (e.estado >= 500 || e.estado === 429)) {
    return e.reintentarSeg !== null ? Math.max(1, e.reintentarSeg) * 1000 : REINTENTO_POR_OMISION_MS
  }
  return null
}

export interface Situacion {
  estadoTurno: TurnoFila['estado_turno']
  ordinal: number | null
  fila: EstadoFila
  /** Hora del servidor estimada (ms). */
  ahoraMs: number
  /** Regla 4: cuándo llamar `turnos/mio` si aún no abre; `null` fuera de la sala previa. */
  objetivoAperturaMs: number | null
  /** La última consulta fue `turnos/mio`: no repetirla enseguida con el mismo estado. */
  trasMio: boolean
}

export type Paso =
  | { tipo: 'mapa' }
  | { tipo: 'agotada' }
  | { tipo: 'cerrada' }
  | { tipo: 'estado'; enMs: number }
  | { tipo: 'mio'; enMs: number }

/** Qué hacer ahora según E07 §5 (reglas 2 a 6). */
export function siguientePaso(s: Situacion, aleatorio: Aleatorio): Paso {
  if (s.estadoTurno === 'admitido') return { tipo: 'mapa' }
  // Regla 5: agotada → aviso y no se consulta más. Cerrada: la función vuelve a `general` (E09 §6.1).
  if (s.fila.estado === 'agotada') return { tipo: 'agotada' }
  if (s.fila.estado === 'cerrada') return { tipo: 'cerrada' }
  const sondeo = intervaloSondeoMs(s.fila.sondeo_seg, aleatorio)
  if (s.estadoTurno === 'antes_de_apertura') {
    // Regla 4; mientras tanto, regla 2 (el estado puede pasar a agotada o cambiar `abre_en`).
    const falta = (s.objetivoAperturaMs ?? s.ahoraMs) - s.ahoraMs
    return falta <= sondeo ? { tipo: 'mio', enMs: Math.max(0, falta) } : { tipo: 'estado', enMs: sondeo }
  }
  // Regla 3: ya me alcanzaron → `turnos/mio`. Si recién respondió `en_espera`, se espera un sondeo.
  if (s.ordinal !== null && s.fila.admitidos_hasta >= s.ordinal && !s.trasMio) return { tipo: 'mio', enMs: 0 }
  return { tipo: 'estado', enMs: sondeo }
}

export interface Vista {
  tipo: 'previa' | 'espera' | 'pausa' | 'entrando'
  posicion: number | null
  espera: string
}

/** Lo que muestra la pantalla mientras espera. */
export function vistaDe(estadoTurno: TurnoFila['estado_turno'], ordinal: number | null, fila: EstadoFila): Vista {
  if (estadoTurno === 'antes_de_apertura' || ordinal === null) return { tipo: 'previa', posicion: null, espera: '' }
  const pos = posicion(ordinal, fila.admitidos_hasta)
  const espera = textoEspera(esperaEstimadaSeg(pos, fila.ritmo_por_min))
  if (estadoTurno === 'admitido' || pos === 0) return { tipo: 'entrando', posicion: 0, espera }
  return { tipo: fila.en_pausa ? 'pausa' : 'espera', posicion: pos, espera }
}

/** Texto para la región `aria-live`: posición y espera (o el estado, si no hay posición). */
export function textoAnuncio(v: Vista): string {
  switch (v.tipo) {
    case 'previa':
      return 'Estás en la sala previa. Te daremos tu lugar en la fila cuando abra la venta.'
    case 'entrando':
      return 'Es tu turno. Abriendo el mapa de asientos.'
    case 'pausa':
      return `Fila en pausa. Tu posición: ${v.posicion}.`
    default:
      return `Tu posición: ${v.posicion}. Espera estimada: ${v.espera}.`
  }
}

/** Anunciar si cambió el tipo de vista o pasaron 30 s desde el último anuncio. */
export function debeAnunciar(anterior: { tipo: Vista['tipo']; enMs: number } | null, v: Vista, ahoraMs: number): boolean {
  if (anterior === null || anterior.tipo !== v.tipo) return true
  return ahoraMs - anterior.enMs >= ANUNCIO_CADA_MS
}
