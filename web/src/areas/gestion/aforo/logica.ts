// Lógica del tablero de aforo (E12 §3 "Aforo en vivo y lectores"; E07 §8; E08 §3; RF-SUP-01, 02;
// RN-38), sin React ni red, para probarla con Vitest. La alerta del 90 % la decide el servidor
// (`en_alerta` o el evento `aforo.alerta`): aquí no se compara ningún umbral.
import type { AforoFuncion, Lector } from '../../../api/tipos'
import { ZONA } from '../../../componentes/formatos'

export interface Tablero {
  items: AforoFuncion[]
  conteoCompleto: boolean
}

const numero = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/** Ordena como se lee en la puerta: por hora de inicio y luego por sala. */
export function ordenarAforo(items: readonly AforoFuncion[]): AforoFuncion[] {
  return [...items].sort((a, b) => Date.parse(a.inicia_en) - Date.parse(b.inicia_en) || a.sala_numero - b.sala_numero)
}

export function desdeRespuesta(r: { items: AforoFuncion[]; conteo_completo: boolean }): Tablero {
  return { items: ordenarAforo(r.items), conteoCompleto: r.conteo_completo }
}

/**
 * `aforo.actualizado` `{funcion_id, dentro, capacidad, porcentaje}` (E08 §3.2). Si la función no
 * está en el tablero (acaba de abrir su ingreso), hay que pedir la instantánea: `desconocida`.
 * `en_alerta` no cambia aquí: solo lo cambian la instantánea o `aforo.alerta`.
 */
export function aplicarActualizado(t: Tablero, datos: Record<string, unknown>): { tablero: Tablero; desconocida: boolean } {
  const id = typeof datos.funcion_id === 'string' ? datos.funcion_id : null
  const dentro = numero(datos.dentro)
  if (!id || dentro === null) return { tablero: t, desconocida: false }
  if (!t.items.some((f) => f.funcion_id === id)) return { tablero: t, desconocida: true }
  return {
    desconocida: false,
    tablero: {
      ...t,
      items: t.items.map((f) =>
        f.funcion_id === id
          ? { ...f, dentro, capacidad: numero(datos.capacidad) ?? f.capacidad, porcentaje: numero(datos.porcentaje) ?? f.porcentaje }
          : f,
      ),
    },
  }
}

/** `aforo.alerta` `{funcion_id, sala_numero, dentro, capacidad, porcentaje}`: marca y texto para anunciar. */
export function aplicarAlerta(t: Tablero, datos: Record<string, unknown>): { tablero: Tablero; anuncio: string; desconocida: boolean } {
  const id = typeof datos.funcion_id === 'string' ? datos.funcion_id : null
  if (!id) return { tablero: t, anuncio: '', desconocida: false }
  const previa = t.items.find((f) => f.funcion_id === id)
  const sala = numero(datos.sala_numero) ?? previa?.sala_numero
  const dentro = numero(datos.dentro) ?? previa?.dentro
  const capacidad = numero(datos.capacidad) ?? previa?.capacidad
  const porcentaje = numero(datos.porcentaje) ?? previa?.porcentaje
  const donde = sala !== undefined ? `la sala ${sala}` : 'una sala'
  const cuantos = dentro !== undefined && capacidad !== undefined ? ` (${dentro} de ${capacidad} personas)` : ''
  const anuncio = `Alerta de aforo: ${donde} llegó al ${porcentajeTexto(porcentaje ?? 0)}${cuantos}.`
  if (!previa) return { tablero: t, anuncio, desconocida: true }
  return {
    desconocida: false,
    anuncio,
    tablero: {
      ...t,
      items: t.items.map((f) =>
        f.funcion_id === id
          ? { ...f, en_alerta: true, dentro: dentro ?? f.dentro, capacidad: capacidad ?? f.capacidad, porcentaje: porcentaje ?? f.porcentaje }
          : f,
      ),
    },
  }
}

/**
 * Anuncio cuando una instantánea trae funciones que antes no estaban en alerta (p. ej. el evento se
 * perdió y llegó un `resincronizar`). Así la alerta se anuncia una vez aunque no llegue el evento.
 */
export function alertasNuevas(antes: Tablero | null, despues: Tablero): string {
  const previas = new Set((antes?.items ?? []).filter((f) => f.en_alerta).map((f) => f.funcion_id))
  const nuevas = despues.items.filter((f) => f.en_alerta && !previas.has(f.funcion_id))
  if (!antes || nuevas.length === 0) return ''
  return nuevas.map((f) => `Alerta de aforo: la sala ${f.sala_numero} llegó al ${porcentajeTexto(f.porcentaje)} (${f.dentro} de ${f.capacidad} personas).`).join(' ')
}

const fmtPorcentaje = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 1 })

/** 66.666 → "66.7 %". El porcentaje viene del servidor; aquí solo se le da formato. */
export const porcentajeTexto = (p: number) => `${fmtPorcentaje.format(p)} %`

const fmtHoraSegundos = new Intl.DateTimeFormat('es-PE', {
  timeZone: ZONA,
  hour: 'numeric',
  minute: '2-digit',
  second: '2-digit',
  hour12: true,
})

/** "11:15:07 p. m." en hora de Lima, o "nunca". El latido importa al segundo (60 s, E07 §8). */
export function horaConSegundos(instante: string | null): string {
  if (!instante) return 'nunca'
  const d = new Date(instante)
  return Number.isNaN(d.getTime()) ? 'nunca' : fmtHoraSegundos.format(d).replace(/[\u00a0\u202f]/g, ' ')
}

export const ordenarLectores = (ls: readonly Lector[]) =>
  [...ls].sort((a, b) => Number(a.en_linea) - Number(b.en_linea) || b.pendientes_reportados - a.pendientes_reportados || a.nombre.localeCompare(b.nombre, 'es'))

/** Cada cuánto se vuelven a pedir los lectores (no tienen eventos en vivo) mientras la pestaña se ve. */
export const REFRESCO_LECTORES_MS = 20_000

export const AVISO_CONTEO_INCOMPLETO = 'El conteo puede estar incompleto, hay lectores sin sincronizar.'
