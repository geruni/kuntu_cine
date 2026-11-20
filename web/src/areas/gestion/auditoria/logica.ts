// Lógica de la consulta de auditoría (duda 310), sin React.
import { esUuid } from '../finanzas/logica'
import { errorDeRango } from '../panel/logica'

export interface FiltrosAuditoria {
  entidad: string
  accion: string
  actorId: string
  desde: string
  hasta: string
}

export const FILTROS_VACIOS: FiltrosAuditoria = { entidad: '', accion: '', actorId: '', desde: '', hasta: '' }
export const POR_PAGINA_AUDITORIA = 50

/** Todos los filtros son opcionales, pero lo que se escribe debe tener forma. */
export function errorDeFiltros(f: FiltrosAuditoria): string | null {
  if (f.actorId.trim() && !esUuid(f.actorId)) return 'El actor es un identificador de 36 caracteres.'
  if (f.desde && f.hasta) {
    const e = errorDeRango(f.desde, f.hasta)
    if (e && !e.startsWith('Elige como máximo')) return e
  }
  return null
}

/** Parámetros de `GET /admin/auditoria`; lo vacío no se envía. */
export function consultaAuditoria(f: FiltrosAuditoria, cursor?: string) {
  return {
    entidad: f.entidad.trim() || undefined,
    accion: f.accion.trim() || undefined,
    actor_id: f.actorId.trim() || undefined,
    desde: f.desde || undefined,
    hasta: f.hasta || undefined,
    limite: POR_PAGINA_AUDITORIA,
    cursor,
  }
}
