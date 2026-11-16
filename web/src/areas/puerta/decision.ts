// Lógica pura del lector (E09 §10.2): la decisión sin conexión, el reloj lógico híbrido y el
// orden de la sincronización. Sin React, sin red y sin IndexedDB: todo se prueba con Vitest.
import type { EstadoEntrada, Manifiesto } from '../../api/tipos'
import type { SesionLector } from './almacen'
import type { CargaQR } from './token'

export type TipoValidacion = 'ingreso' | 'salida' | 'reingreso'

/** Motivos de rechazo de la puerta (E02 §11). */
export type Motivo =
  | 'QR_ILEGIBLE'
  | 'FIRMA_INVALIDA'
  | 'OTRA_SEDE'
  | 'OTRA_FUNCION'
  | 'FUERA_DE_HORARIO'
  | 'ENTRADA_ANULADA'
  | 'ENTRADA_EN_REVENTA'
  | 'ENTRADA_YA_USADA'
  | 'ENTRADA_VENCIDA'
  | 'ENTRADA_DESCONOCIDA'
  | 'ASIENTO_YA_INGRESADO'
  | 'ENTRADA_NO_INGRESADA'
  | 'SIN_SALIDA_REGISTRADA'

export const MOTIVOS: readonly Motivo[] = [
  'QR_ILEGIBLE', 'FIRMA_INVALIDA', 'OTRA_SEDE', 'OTRA_FUNCION', 'FUERA_DE_HORARIO', 'ENTRADA_ANULADA',
  'ENTRADA_EN_REVENTA', 'ENTRADA_YA_USADA', 'ENTRADA_VENCIDA', 'ENTRADA_DESCONOCIDA', 'ASIENTO_YA_INGRESADO',
  'ENTRADA_NO_INGRESADA', 'SIN_SALIDA_REGISTRADA',
]

export interface EntradaLocal {
  id: string
  asiento_etiqueta: string
  estado: EstadoEntrada
  tipo_entrada: string
  requiere_documento: boolean
  fuera: boolean
}

/** Una función del manifiesto, con la hora en que se descargó (E09 §10.2: "manifiesto (por función)"). */
export interface FuncionLocal {
  id: string
  sede_codigo: string
  sala_numero: number
  pelicula_titulo: string
  clasificacion: string
  inicia_en: string
  termina_en: string
  /** `manifiesto.generado_en` en ms: lo emitido después no puede estar en él (RN-39). */
  generado_ms: number
  entradas: Record<string, EntradaLocal>
}

/** Lo que el lector hizo con una entrada: `{fuera}` (E09 §10.2) y cuándo, para "YA USADA a las …". */
export interface Usada {
  fuera: boolean
  en_ms: number
}

/** Estado local del lector. Ningún campo lleva datos personales. */
export interface EstadoLocal {
  sedeCodigo: string | null
  activas: readonly string[]
  abreMinAntes: number
  cierraMinDespues: number
  manifiesto: Readonly<Record<string, FuncionLocal>>
  usadas: Readonly<Record<string, Usada>>
  /** `<funcion_id>|<asiento>` → entrada. */
  asientos: Readonly<Record<string, string>>
}

export const claveAsiento = (funcionId: string, asiento: string) => `${funcionId}|${asiento}`

/** Lo que hay que guardar si se acepta. */
export interface Cambios {
  usada: [string, Usada]
  asiento?: [string, string]
}

export type DecisionLocal =
  | { resultado: 'aceptada'; cambios: Cambios }
  | { resultado: 'rechazada'; motivo: Motivo; usadaEnMs?: number }

const MIN = 60_000
const rechazo = (motivo: Motivo, usadaEnMs?: number): DecisionLocal =>
  usadaEnMs === undefined ? { resultado: 'rechazada', motivo } : { resultado: 'rechazada', motivo, usadaEnMs }

const POR_ESTADO: Partial<Record<EstadoEntrada, Motivo>> = {
  anulada: 'ENTRADA_ANULADA',
  en_reventa: 'ENTRADA_EN_REVENTA',
  vencida: 'ENTRADA_VENCIDA',
}

/**
 * ¿Se emitió con seguridad antes de la descarga? `carga.m` son segundos enteros (la emisión cae en
 * `[m, m + 1)`) y `generado_en` trae fracciones: una entrada emitida en el mismo segundo que el
 * manifiesto, pero después, daría `m ≤ generado_en` y se rechazaría por error. Por eso solo cuenta
 * como anterior si `m + 1 ≤ generado_en`; si pudo emitirse después, se acepta (RN-39, duda 181).
 */
export function emitidaAntesDe(mSegundos: number, generadoMs: number): boolean {
  return (mSegundos + 1) * 1000 <= generadoMs
}

/**
 * E09 §10.2, paso 3: la decisión sin conexión, en el orden del diseño. `carga` ya pasó la firma.
 * `ahoraMs` es el reloj del dispositivo (V03 §2).
 */
export function decidirSinConexion(estado: EstadoLocal, carga: CargaQR, tipo: TipoValidacion, ahoraMs: number): DecisionLocal {
  if (estado.sedeCodigo === null || carga.s !== estado.sedeCodigo) return rechazo('OTRA_SEDE')
  if (!estado.activas.includes(carga.f)) return rechazo('OTRA_FUNCION')
  const funcion = estado.manifiesto[carga.f]
  const enManifiesto = funcion?.entradas[carga.e]
  const local = estado.usadas[carga.e]

  if (tipo === 'ingreso') {
    // RN-36 con los parámetros del manifiesto; los bordes cuentan, como en el servidor.
    const inicio = carga.i * 1000
    if (ahoraMs < inicio - estado.abreMinAntes * MIN || ahoraMs > inicio + estado.cierraMinDespues * MIN) {
      return rechazo('FUERA_DE_HORARIO')
    }
    if (enManifiesto) {
      const porEstado = POR_ESTADO[enManifiesto.estado]
      if (porEstado) return rechazo(porEstado)
      if (enManifiesto.estado === 'usada') return rechazo('ENTRADA_YA_USADA', local?.en_ms)
    } else if (!funcion || emitidaAntesDe(carga.m, funcion.generado_ms)) {
      // Ya existía cuando se descargó el manifiesto y no está: no es de esta función (derivar).
      return rechazo('ENTRADA_DESCONOCIDA')
    }
    // Si no está y se emitió después de la descarga, se sigue (RN-39).
    if (local) return rechazo('ENTRADA_YA_USADA', local.en_ms)
    const ocupado = estado.asientos[claveAsiento(carga.f, carga.a)]
    if (ocupado !== undefined && ocupado !== carga.e) return rechazo('ASIENTO_YA_INGRESADO')
    return {
      resultado: 'aceptada',
      cambios: { usada: [carga.e, { fuera: false, en_ms: ahoraMs }], asiento: [claveAsiento(carga.f, carga.a), carga.e] },
    }
  }

  // Salida y reingreso: las reglas de §10.1 con usadas[e].fuera. Lo que hizo este lector manda
  // sobre el manifiesto (puede no haberse sincronizado todavía).
  const usada = local !== undefined || enManifiesto?.estado === 'usada'
  const fuera = local ? local.fuera : enManifiesto?.fuera === true
  if (tipo === 'salida') {
    if (usada && !fuera) return { resultado: 'aceptada', cambios: { usada: [carga.e, { fuera: true, en_ms: local?.en_ms ?? ahoraMs }] } }
    return rechazo('ENTRADA_NO_INGRESADA')
  }
  // Reingreso "hasta termina_en": después, FUERA_DE_HORARIO, antes de mirar el estado (duda 146).
  if (funcion && ahoraMs > Date.parse(funcion.termina_en)) return rechazo('FUERA_DE_HORARIO')
  if (usada && fuera) return { resultado: 'aceptada', cambios: { usada: [carga.e, { fuera: false, en_ms: local?.en_ms ?? ahoraMs }] } }
  return rechazo('SIN_SALIDA_REGISTRADA')
}

/** Lo que muestra el lector para verificar (RF-ING-05). El manifiesto manda sobre `d & 1` (duda 157). */
export interface Verificar {
  documento: boolean
  /** Texto del documento si el servidor lo dio; si no, el tipo de entrada ("adulto mayor"). */
  documentoTexto: string | null
  edad18: boolean
}

const NOMBRE_POR_ABREVIATURA: Record<string, string> = {
  AD: 'adulto',
  NI: 'niño',
  AM: 'adulto mayor',
  DI: 'discapacidad',
  CO: 'cortesía',
}

export function nombreTipo(tipo: string): string {
  return tipo === 'nino' ? 'niño' : tipo.replace(/_/g, ' ')
}

export function verificarSinConexion(estado: EstadoLocal, carga: CargaQR): Verificar {
  const funcion = estado.manifiesto[carga.f]
  const e = funcion?.entradas[carga.e]
  const tipo = e ? nombreTipo(e.tipo_entrada) : (NOMBRE_POR_ABREVIATURA[carga.t] ?? null)
  const documento = e ? e.requiere_documento : (carga.d & 1) === 1
  return {
    documento,
    documentoTexto: documento ? tipo : null,
    edad18: (carga.d & 2) === 2 || funcion?.clasificacion === 'M18',
  }
}

// --- Reloj lógico híbrido (E09 §10.2, E02 §14) ---------------------------------------------

export interface Hlc {
  ms: number
  contador: number
}

const MAX_CONTADOR = 999_999

/**
 * `ms = max(reloj local, último ms del servidor, último ms propio)`; si `ms` no avanzó, sube el
 * contador; si avanzó, vuelve a 0. Si el contador se agotara (un millón en el mismo ms), se
 * adelanta un ms para no salirse de los 6 dígitos.
 */
export function siguienteHlc(previo: Hlc | null, localMs: number, servidorMs: number): Hlc {
  const ultimo = previo?.ms ?? 0
  const ms = Math.max(Math.trunc(localMs), Math.trunc(servidorMs), ultimo)
  if (previo && ms === ultimo) {
    return previo.contador < MAX_CONTADOR ? { ms, contador: previo.contador + 1 } : { ms: ms + 1, contador: 0 }
  }
  return { ms, contador: 0 }
}

/** `<ms, 13 dígitos>-<contador, 6 dígitos>-<dispositivo_id>`: termina en el propio lector (duda 168). */
export function formatoHlc(h: Hlc, dispositivoId: string): string {
  return `${String(h.ms).padStart(13, '0')}-${String(h.contador).padStart(6, '0')}-${dispositivoId.toLowerCase()}`
}

// --- Pendientes y sincronización (E07 §8.3, E09 §10.2) --------------------------------------

/** Una validación hecha sin conexión, tal como la pide `POST /ingreso/sincronizaciones`. */
export interface Pendiente {
  id: string
  tipo: TipoValidacion
  entrada_id: string | null
  funcion_id: string | null
  resultado: 'aceptada' | 'rechazada'
  motivo_rechazo: Motivo | null
  ocurrida_en: string
  hlc: string
}

export const MAX_LOTE = 500

/** Los primeros `MAX_LOTE` en orden de `hlc` (con ancho fijo, el orden de texto es el del reloj). */
export function loteParaSincronizar(pendientes: readonly Pendiente[], max = MAX_LOTE): Pendiente[] {
  return [...pendientes].sort((a, b) => (a.hlc < b.hlc ? -1 : a.hlc > b.hlc ? 1 : 0)).slice(0, max)
}

/** Los ids que el servidor confirmó (`registrada` o `ya_registrada`): solo esos se borran. */
export function confirmados(enviados: readonly Pendiente[], resultados: readonly { id: string; estado: string }[]): string[] {
  const enviadosIds = new Set(enviados.map((p) => p.id))
  return resultados
    .filter((r) => (r.estado === 'registrada' || r.estado === 'ya_registrada') && enviadosIds.has(r.id))
    .map((r) => r.id)
}

/**
 * Un ítem mal formado hace `422` a toda la petición (duda 168): antes de mandarlo se revisa con
 * las mismas reglas del servidor. Lo que no cumple no se manda, para no trabar la cola.
 */
export function pendienteBienFormado(p: Pendiente, dispositivoId: string): boolean {
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
  if (!uuid.test(p.id)) return false
  if (!/^\d{13}-\d{6}-/.test(p.hlc) || p.hlc.slice(21).toLowerCase() !== dispositivoId.toLowerCase()) return false
  if (p.entrada_id !== null && !uuid.test(p.entrada_id)) return false
  if (p.funcion_id !== null && !uuid.test(p.funcion_id)) return false
  if (p.resultado === 'aceptada') return p.motivo_rechazo === null && p.entrada_id !== null
  return p.motivo_rechazo !== null && MOTIVOS.includes(p.motivo_rechazo)
}

/** Aplica los cambios de una aceptación al estado en memoria (el mismo efecto que en IndexedDB). */
export function aplicarCambios(estado: EstadoLocal, cambios: Cambios): EstadoLocal {
  const [e, usada] = cambios.usada
  return {
    ...estado,
    usadas: { ...estado.usadas, [e]: usada },
    asientos: cambios.asiento ? { ...estado.asientos, [cambios.asiento[0]]: cambios.asiento[1] } : estado.asientos,
  }
}

/** Lo que una respuesta del servidor deja en el estado local (E09 §10.2: "actualizar el estado local"). */
export function cambiosDeServidor(
  tipo: TipoValidacion,
  carga: CargaQR,
  aceptada: boolean,
  previa: Usada | undefined,
  ahoraMs: number,
): Cambios | null {
  if (!aceptada) return null
  if (tipo === 'ingreso') {
    return { usada: [carga.e, { fuera: false, en_ms: ahoraMs }], asiento: [claveAsiento(carga.f, carga.a), carga.e] }
  }
  return { usada: [carga.e, { fuera: tipo === 'salida', en_ms: previa?.en_ms ?? ahoraMs }] }
}

/** Manifiesto de la API → funciones locales y la sesión del lector. */
export function desdeManifiesto(m: Manifiesto, activas: readonly string[]): { funciones: FuncionLocal[]; sesion: SesionLector } {
  const generado = Date.parse(m.generado_en)
  const funciones = m.funciones.map(
    (f): FuncionLocal => ({
      id: f.id.toLowerCase(),
      sede_codigo: f.sede_codigo,
      sala_numero: f.sala_numero,
      pelicula_titulo: f.pelicula_titulo,
      clasificacion: f.clasificacion,
      inicia_en: f.inicia_en,
      termina_en: f.termina_en,
      generado_ms: generado,
      entradas: Object.fromEntries(f.entradas.map((e) => [e.id.toLowerCase(), { ...e, id: e.id.toLowerCase() }])),
    }),
  )
  return {
    funciones,
    sesion: {
      activas: activas.map((a) => a.toLowerCase()),
      // Todas las funciones del manifiesto son de la sede del lector (el servidor lo exige).
      sedeCodigo: funciones[0]?.sede_codigo ?? null,
      abreMinAntes: m.parametros.ingreso_abre_min_antes,
      cierraMinDespues: m.parametros.ingreso_cierra_min_despues,
      servidorMs: Number.isFinite(generado) ? generado : 0,
    },
  }
}
