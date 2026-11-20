// Lógica de la pantalla de reclamos de gestión (RNF-LEG-03; E07 §10), sin React ni red.
import type { ReclamoCompleto } from '../../../api/tipos'
import { fechaLima } from '../../../componentes/formatos'

const DIA_MS = 86_400_000

/** Días de calendario de Lima entre hoy y el vencimiento (negativo si ya venció). */
export function diasParaVencer(venceEn: string, ahora: Date): number {
  const a = Date.parse(`${fechaLima(ahora)}T12:00:00-05:00`)
  const b = Date.parse(`${fechaLima(venceEn)}T12:00:00-05:00`)
  return Math.round((b - a) / DIA_MS)
}

/** El plazo en palabras y si urge (vence hoy o mañana, o ya venció). Un respondido no urge. */
export function plazoDe(r: Pick<ReclamoCompleto, 'estado' | 'vence_en' | 'respondido_en'>, ahora: Date) {
  if (r.estado === 'respondido') {
    const aTiempo = r.respondido_en !== null && Date.parse(r.respondido_en) <= Date.parse(r.vence_en)
    return { texto: aTiempo ? 'Respondido a tiempo' : 'Respondido fuera de plazo', urge: false }
  }
  if (Date.parse(r.vence_en) < ahora.getTime()) {
    const d = -diasParaVencer(r.vence_en, ahora)
    return { texto: d <= 0 ? 'Venció hoy' : d === 1 ? 'Venció ayer' : `Venció hace ${d} días`, urge: true }
  }
  const d = diasParaVencer(r.vence_en, ahora)
  if (d <= 0) return { texto: 'Vence hoy', urge: true }
  if (d === 1) return { texto: 'Vence mañana', urge: true }
  return { texto: `Vence en ${d} días`, urge: false }
}

export type FiltroReclamos = 'pendientes' | 'respondidos' | 'todos'

/** Los sin responder primero por vencimiento (el más urgente arriba); los demás, del más nuevo. */
export function filtrarReclamos(items: ReclamoCompleto[], filtro: FiltroReclamos): ReclamoCompleto[] {
  if (filtro === 'pendientes') {
    return items.filter((r) => r.estado !== 'respondido').sort((a, b) => Date.parse(a.vence_en) - Date.parse(b.vence_en))
  }
  if (filtro === 'respondidos') return items.filter((r) => r.estado === 'respondido')
  return items
}

export const RESPUESTA_MIN = 20 // E07 §10

/** Error de la respuesta antes de enviarla, o `null`. */
export function revisarRespuesta(texto: string): string | null {
  const largo = texto.trim().length
  if (largo === 0) return 'Escribe la respuesta: le llegará por correo a quien reclamó.'
  if (largo < RESPUESTA_MIN) return `La respuesta debe tener al menos ${RESPUESTA_MIN} caracteres (lleva ${largo}).`
  return null
}

export const ESTADO_RECLAMO_GESTION: Record<string, string> = {
  registrado: 'Registrado',
  en_atencion: 'En atención',
  respondido: 'Respondido',
}

export const DOC_TIPO: Record<string, string> = { dni: 'DNI', ce: 'Carné de extranjería', pasaporte: 'Pasaporte', ruc: 'RUC' }
