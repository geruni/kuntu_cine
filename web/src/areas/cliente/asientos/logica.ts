// Lógica de la pantalla "Asientos" (E12 §2 paso 2, §4), sin React ni red: así se prueba con Vitest.
// El servidor manda (E12 §1.5): la selección es solo local hasta "Apartar", y el estado de cada
// asiento es el último que llegó con la `version` más alta (E08 §3.3 regla 3).
import { ErrorApi } from '../../../api/cliente'
import { aplicarCambiosAsientos, type EstadoAsiento } from '../../../api/sse'
import type { Apartado, AsientoMapa, MapaFuncion, MiApartado } from '../../../api/tipos'
import { mensajeDeError } from '../../../componentes/errores'
import { soles } from '../../../componentes/formatos'

/** E07 §6: `asiento_ids` de 1 a 10 por apartado. El tope real lo da el servidor (`LIMITE_ASIENTOS`). */
export const MAX_SELECCION = 10

export interface EstadoMapa {
  funcionId: string
  filas: string[]
  columnas: number
  precios: MapaFuncion['precios']
  /** Datos fijos de cada asiento, en orden de fila y columna. */
  asientos: AsientoMapa[]
  porId: ReadonlyMap<string, AsientoMapa>
  /** Estado en vivo de cada asiento, con su `version`. */
  vivos: ReadonlyMap<string, EstadoAsiento>
  miApartado: MiApartado | null
  /** Hora del servidor menos hora local, en ms: el contador usa la hora del servidor. */
  desfaseMs: number
  /** Selección local (aún no apartada), en el orden en que se eligió. */
  seleccion: string[]
  /** Asientos que otro tomó al apartar (`ASIENTO_NO_DISPONIBLE`) y que quedarían solos (`ASIENTO_AISLADO`). */
  perdidos: string[]
  aislados: string[]
  /** Texto para la región `aria-live="polite"`: solo lo que afecta a la selección (E12 §4). */
  anuncio: string
}

export type Accion =
  | { tipo: 'instantanea'; mapa: MapaFuncion; recibidoMs: number }
  | { tipo: 'cambios'; cambios: { asiento_id: string; estado: string; version: number }[] }
  | { tipo: 'alternar'; id: string }
  | { tipo: 'elegir'; ids: string[] }
  | { tipo: 'apartado'; apartado: Apartado; recibidoMs: number }
  | { tipo: 'liberado' }
  | { tipo: 'rechazo'; perdidos: string[]; aislados: string[] }

export const etiquetasDe = (estado: Pick<EstadoMapa, 'porId'>, ids: readonly string[]) =>
  ids.map((id) => estado.porId.get(id)?.etiqueta ?? '').filter(Boolean)

const lista = new Intl.ListFormat('es', { style: 'long', type: 'conjunction' })

function anunciarPerdidos(etiquetas: string[]): string {
  if (etiquetas.length === 0) return ''
  return etiquetas.length === 1
    ? `El asiento ${etiquetas[0]} ya no está disponible.`
    : `Los asientos ${lista.format(etiquetas)} ya no están disponibles.`
}

/** Quita de la selección lo que dejó de estar libre y arma el anuncio de lo que se perdió. */
function depurarSeleccion(estado: EstadoMapa): EstadoMapa {
  const fuera = estado.seleccion.filter((id) => estado.vivos.get(id)?.estado !== 'libre')
  if (fuera.length === 0) return estado
  return {
    ...estado,
    seleccion: estado.seleccion.filter((id) => !fuera.includes(id)),
    anuncio: anunciarPerdidos(etiquetasDe(estado, fuera)),
  }
}

/**
 * Aplica una instantánea del mapa. Por asiento gana la `version` más alta: una instantánea pedida
 * antes que un cambio en vivo puede llegar después, y no debe deshacerlo (las versiones solo crecen).
 */
export function aplicarInstantanea(previo: EstadoMapa | null, mapa: MapaFuncion, recibidoMs: number): EstadoMapa {
  const vivos = new Map<string, EstadoAsiento>()
  for (const a of mapa.asientos) {
    const local = previo?.vivos.get(a.id)
    vivos.set(a.id, local && local.version > a.version ? local : { estado: a.estado, version: a.version })
  }
  const asientos = [...mapa.asientos].sort(
    (x, y) => mapa.sala.filas.indexOf(x.fila) - mapa.sala.filas.indexOf(y.fila) || x.columna - y.columna,
  )
  const generado = Date.parse(mapa.generado_en)
  const siguiente: EstadoMapa = {
    funcionId: mapa.funcion_id,
    filas: mapa.sala.filas,
    columnas: mapa.sala.columnas,
    precios: mapa.precios,
    asientos,
    porId: new Map(asientos.map((a) => [a.id, a])),
    vivos,
    miApartado: mapa.mi_apartado,
    desfaseMs: Number.isNaN(generado) ? (previo?.desfaseMs ?? 0) : generado - recibidoMs,
    // Con un apartado activo no se elige nada más hasta liberarlo (RN-12: uno por función).
    seleccion: mapa.mi_apartado ? [] : (previo?.seleccion ?? []),
    perdidos: previo?.perdidos ?? [],
    aislados: previo?.aislados ?? [],
    anuncio: '',
  }
  return depurarSeleccion(siguiente)
}

export function reducir(estado: EstadoMapa | null, accion: Accion): EstadoMapa | null {
  if (accion.tipo === 'instantanea') return aplicarInstantanea(estado, accion.mapa, accion.recibidoMs)
  if (!estado) return estado
  switch (accion.tipo) {
    case 'cambios': {
      const { mapa, cambiados } = aplicarCambiosAsientos(estado.vivos, accion.cambios)
      if (cambiados.length === 0) return estado
      return depurarSeleccion({ ...estado, vivos: mapa, anuncio: '' })
    }
    case 'alternar': {
      if (estado.miApartado || estado.vivos.get(accion.id)?.estado !== 'libre') return estado
      const ya = estado.seleccion.includes(accion.id)
      if (!ya && estado.seleccion.length >= MAX_SELECCION) return estado
      return {
        ...estado,
        seleccion: ya ? estado.seleccion.filter((id) => id !== accion.id) : [...estado.seleccion, accion.id],
        perdidos: estado.perdidos.filter((id) => id !== accion.id),
        aislados: estado.aislados.filter((id) => id !== accion.id),
        anuncio: '',
      }
    }
    case 'elegir': {
      if (estado.miApartado) return estado
      const libres = accion.ids.filter((id) => estado.vivos.get(id)?.estado === 'libre')
      return { ...estado, seleccion: [...new Set(libres)].slice(0, MAX_SELECCION), perdidos: [], aislados: [], anuncio: '' }
    }
    case 'apartado': {
      const ap = accion.apartado
      const ids = ap.asientos.map((a) => a.asiento_id)
      const creado = Date.parse(ap.creado_en)
      return {
        ...estado,
        miApartado: { id: ap.id, vence_en: ap.vence_en, asiento_ids: ids },
        // El servidor ya los tiene: se marcan apartados sin tocar la versión, para que el
        // `asientos.cambiados` que llega después (versión mayor) se siga aplicando.
        vivos: new Map(
          [...estado.vivos].map(([id, v]) => [id, ids.includes(id) ? { ...v, estado: 'apartado' } : v]),
        ),
        desfaseMs: Number.isNaN(creado) ? estado.desfaseMs : creado - accion.recibidoMs,
        seleccion: [],
        perdidos: [],
        aislados: [],
        anuncio: '',
      }
    }
    case 'liberado':
      return { ...estado, miApartado: null, seleccion: [], anuncio: '' }
    case 'rechazo':
      return {
        ...estado,
        // Los perdidos se marcan no libres al instante; la instantánea que sigue trae su estado real.
        vivos: new Map(
          [...estado.vivos].map(([id, v]) =>
            accion.perdidos.includes(id) && v.estado === 'libre' ? [id, { ...v, estado: 'apartado' }] : [id, v],
          ),
        ),
        seleccion: estado.seleccion.filter((id) => !accion.perdidos.includes(id)),
        perdidos: accion.perdidos,
        aislados: accion.aislados,
        anuncio: '',
      }
  }
}

// --- Nombre accesible (E12 §4) ---------------------------------------------------------------

const TEXTO_ESTADO: Record<string, string> = {
  libre: 'libre',
  apartado: 'apartado por otra persona',
  vendido: 'vendido',
  bloqueado: 'no disponible',
}

const TEXTO_TIPO: Record<string, string> = {
  silla_ruedas: 'espacio para silla de ruedas',
  acompanante: 'asiento para acompañante',
}

/**
 * Precio que se muestra en el asiento, tal como viene del mapa: el de adulto de su clase; en un
 * espacio para silla de ruedas, el único tipo que admite (`discapacidad`, E07 §6.1).
 */
export function precioDe(asiento: AsientoMapa, precios: MapaFuncion['precios']): string | null {
  const clase = precios[asiento.clase_precio]
  if (!clase) return null
  const tipo = asiento.tipo === 'silla_ruedas' ? 'discapacidad' : 'adulto'
  return clase[tipo] ?? null
}

export type Vista = 'libre' | 'seleccionado' | 'mio' | 'apartado' | 'vendido' | 'bloqueado'

/** Cómo se dibuja el asiento: mezcla el estado del servidor con la selección local. */
export function vistaDe(estado: EstadoMapa, id: string): Vista {
  const vivo = estado.vivos.get(id)?.estado ?? 'bloqueado'
  if (estado.miApartado?.asiento_ids.includes(id) && vivo === 'apartado') return 'mio'
  if (vivo === 'libre') return estado.seleccion.includes(id) ? 'seleccionado' : 'libre'
  if (vivo === 'apartado' || vivo === 'vendido') return vivo
  return 'bloqueado'
}

/** "Fila F, asiento 12, libre, S/ 22.00" (E12 §4). */
export function nombreAccesible(estado: EstadoMapa, asiento: AsientoMapa): string {
  const vista = vistaDe(estado, asiento.id)
  const partes = [`Fila ${asiento.fila}`, `asiento ${asiento.numero}`]
  if (vista === 'mio') partes.push('apartado por ti')
  else partes.push(TEXTO_ESTADO[vista === 'seleccionado' ? 'libre' : vista] ?? 'no disponible')
  const precio = precioDe(asiento, estado.precios)
  if (precio && (vista === 'libre' || vista === 'seleccionado' || vista === 'mio')) partes.push(soles(precio))
  const tipo = TEXTO_TIPO[asiento.tipo]
  if (tipo) partes.push(tipo)
  return partes.join(', ')
}

// --- Teclado (E12 §4) ------------------------------------------------------------------------

export type Tecla = 'ArrowLeft' | 'ArrowRight' | 'ArrowUp' | 'ArrowDown' | 'Home' | 'End'

/** Filas del mapa con sus asientos de izquierda a derecha (por `columna`). */
export function filasDe(estado: Pick<EstadoMapa, 'filas' | 'asientos'>): AsientoMapa[][] {
  return estado.filas
    .map((f) => estado.asientos.filter((a) => a.fila === f).sort((x, y) => x.columna - y.columna))
    .filter((fila) => fila.length > 0)
}

/**
 * A qué asiento va el foco desde `actual` con una tecla. Las flechas no saltan de fila por los
 * lados; arriba y abajo van a la columna más cercana (las filas pueden tener pasillos distintos).
 * `Control` + `Inicio`/`Fin` van al primer o último asiento del mapa, como en una cuadrícula ARIA.
 */
export function moverFoco(filas: AsientoMapa[][], actual: string, tecla: Tecla, control = false): string | null {
  const f = filas.findIndex((fila) => fila.some((a) => a.id === actual))
  if (f < 0) return null
  const fila = filas[f]!
  const i = fila.findIndex((a) => a.id === actual)
  switch (tecla) {
    case 'ArrowLeft':
      return fila[Math.max(0, i - 1)]!.id
    case 'ArrowRight':
      return fila[Math.min(fila.length - 1, i + 1)]!.id
    case 'Home':
      return control ? filas[0]![0]!.id : fila[0]!.id
    case 'End': {
      if (!control) return fila[fila.length - 1]!.id
      const ultima = filas[filas.length - 1]!
      return ultima[ultima.length - 1]!.id
    }
    case 'ArrowUp':
    case 'ArrowDown': {
      const destino = filas[tecla === 'ArrowUp' ? f - 1 : f + 1]
      if (!destino) return actual
      const columna = fila[i]!.columna
      let mejor = destino[0]!
      for (const a of destino) {
        if (Math.abs(a.columna - columna) < Math.abs(mejor.columna - columna)) mejor = a
      }
      return mejor.id
    }
  }
}

export const esTecla = (k: string): k is Tecla =>
  ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(k)

// --- Contador del apartado (E12 §1.3, §2) ----------------------------------------------------

/** E12 §2: cuando faltan 60 s el contador cambia de color y se anuncia. */
export const SEGUNDOS_AVISO = 60

/** Segundos enteros que faltan hasta `venceEn`, con la hora del servidor; nunca negativo. */
export function segundosRestantes(venceEn: string, ahoraLocalMs: number, desfaseMs: number): number {
  const vence = Date.parse(venceEn)
  if (Number.isNaN(vence)) return 0
  return Math.max(0, Math.ceil((vence - (ahoraLocalMs + desfaseMs)) / 1000))
}

/** 479 → "7:59". */
export function formatoContador(segundos: number): string {
  const s = Math.max(0, Math.floor(segundos))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export type NivelContador = 'normal' | 'urgente' | 'vencido'

export function nivelContador(segundos: number): NivelContador {
  if (segundos <= 0) return 'vencido'
  return segundos <= SEGUNDOS_AVISO ? 'urgente' : 'normal'
}

/** "7 minutos y 59 segundos", para lectores de pantalla. */
export function contadorEnPalabras(segundos: number): string {
  const m = Math.floor(segundos / 60)
  const s = segundos % 60
  const min = m === 1 ? '1 minuto' : `${m} minutos`
  const seg = s === 1 ? '1 segundo' : `${s} segundos`
  if (m === 0) return seg
  return s === 0 ? min : `${min} y ${seg}`
}

// --- Errores al apartar (E07 §6.1, E12 §2 y §6) -----------------------------------------------

export interface Rechazo {
  mensaje: string
  /** `ASIENTO_NO_DISPONIBLE`: ids de `datos.asiento_ids`. */
  perdidos: string[]
  /** `ASIENTO_AISLADO`: ids de las etiquetas de `datos.asientos_aislados`. */
  aislados: string[]
  /** Pedir la instantánea del mapa: lo que se mostraba ya no es cierto. */
  refrescar: boolean
  sinPase: boolean
}

const textos = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])

export function interpretarRechazo(error: unknown, estado: Pick<EstadoMapa, 'porId' | 'asientos'>): Rechazo {
  const base: Rechazo = { mensaje: mensajeDeError(error), perdidos: [], aislados: [], refrescar: false, sinPase: false }
  if (!(error instanceof ErrorApi)) return base
  switch (error.codigo) {
    case 'ASIENTO_NO_DISPONIBLE': {
      const perdidos = textos(error.datos.asiento_ids).filter((id) => estado.porId.has(id))
      return { ...base, perdidos, refrescar: true, mensaje: mensajeDeError(error, { asientos: etiquetasDe(estado, perdidos) }) }
    }
    case 'ASIENTO_AISLADO': {
      const etiquetas = textos(error.datos.asientos_aislados)
      const aislados = etiquetas
        .map((e) => estado.asientos.find((a) => a.etiqueta === e)?.id)
        .filter((id): id is string => id !== undefined)
      return { ...base, aislados, mensaje: mensajeDeError(error, { asientos: etiquetas }) }
    }
    case 'LIMITE_ASIENTOS': {
      const maximo = typeof error.datos.maximo === 'number' ? error.datos.maximo : undefined
      const yaTiene = typeof error.datos.ya_tiene === 'number' ? error.datos.ya_tiene : undefined
      return { ...base, mensaje: mensajeDeError(error, { maximo, yaTiene, porCompra: yaTiene === undefined }) }
    }
    case 'PASE_REQUERIDO':
      return { ...base, sinPase: true }
    case 'APARTADO_ACTIVO_EXISTENTE':
      return { ...base, refrescar: true }
    default:
      return base
  }
}

// --- Sugerencia (E07 §4, E09 §14) -------------------------------------------------------------

/** Motivos sin bloque de `POST …/sugerencias`. Sus textos siguen la plantilla de E12 §6 (duda 77). */
export function mensajeSugerencia(motivo: string, cantidad: number): string {
  if (motivo === 'PRESUPUESTO_INSUFICIENTE') {
    return `No encontramos ${cantidad === 1 ? 'un asiento' : `${cantidad} asientos juntos`} dentro de tu presupuesto. No se apartó nada. Sube el presupuesto o elige en el mapa.`
  }
  return `No encontramos ${cantidad === 1 ? 'un asiento libre' : `${cantidad} asientos libres juntos`} con esa preferencia. No se apartó nada. Prueba con menos asientos, otra preferencia o elige en el mapa.`
}

/**
 * Presupuesto escrito por la persona → monto de E07 §1 ("50" → "50.00"). `null` si lo dejó vacío;
 * `undefined` si no es un monto válido. Es texto: el dinero nunca pasa por un float.
 */
export function normalizarPresupuesto(texto: string): string | null | undefined {
  const limpio = texto.trim().replace(/^S\/\s*/i, '').replace(',', '.')
  if (limpio === '') return null
  const m = /^(\d{1,6})(?:\.(\d{1,2}))?$/.exec(limpio)
  if (!m) return undefined
  return `${String(Number(m[1]))}.${(m[2] ?? '').padEnd(2, '0')}`
}
