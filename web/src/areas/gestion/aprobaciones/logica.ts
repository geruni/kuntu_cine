// Aprobaciones (E07 §13; E10 §5; RF-GER-08, 09), sin React ni red. Quien pidió una solicitud no la
// resuelve: la pantalla no le ofrece los botones (y si el servidor respondiera
// `AUTOAPROBACION_PROHIBIDA`, se muestra su mensaje). El `resumen` lo arma el módulo que pidió la
// aprobación (precios o cortesías); aquí solo se pone en palabras.
import type { SolicitudAprobacion } from '../../../api/tipos'
import { diaYHora } from '../../../componentes/formatos'
import { conNombresDeSede, textoPorcentaje } from '../precios/logica'

export const TIPO_SOLICITUD: Record<string, string> = {
  cambio_precio: 'Cambio de precios',
  cortesia_masiva: 'Cortesías masivas',
}

/** Solo una pendiente que no pidió la persona de la sesión (E10 §5). */
export function puedeResolver(s: Pick<SolicitudAprobacion, 'estado' | 'solicitante'>, cuentaId: string | null | undefined): boolean {
  return s.estado === 'pendiente' && !!cuentaId && s.solicitante.id !== cuentaId
}

export const esPropia = (s: Pick<SolicitudAprobacion, 'solicitante'>, cuentaId: string | null | undefined) =>
  !!cuentaId && s.solicitante.id === cuentaId

const texto = (v: unknown) => (typeof v === 'string' ? v : typeof v === 'number' ? String(v) : '')

export interface Descripcion {
  titulo: string
  detalle: string[]
  /** Qué pasa al aprobar, para el diálogo de confirmación. */
  alAprobar: string
  alRechazar: string
}

export function describir(s: SolicitudAprobacion, nombreSede: (id: string) => string | undefined): Descripcion {
  const r = s.resumen ?? {}
  const tipo = TIPO_SOLICITUD[s.tipo] ?? s.tipo
  if (s.tipo === 'cambio_precio') {
    const numero = texto(r.numero)
    const desde = texto(r.vigente_desde)
    const cambios = Array.isArray(r.cambios_grandes) ? (r.cambios_grandes as Record<string, unknown>[]) : []
    const detalle: string[] = []
    if (texto(r.nota)) detalle.push(`Nota: ${texto(r.nota)}`)
    if (desde) detalle.push(`Regiría desde ${diaYHora(desde)}${texto(r.vigente_hasta) ? ` hasta ${diaYHora(texto(r.vigente_hasta))}` : ''}`)
    for (const c of cambios) {
      const que = c.tipo === 'regla' ? 'Regla' : 'Precio base'
      const pct = texto(c.cambio_pct)
      detalle.push(`${que} ${conNombresDeSede(texto(c.nombre), nombreSede)}: ${pct ? textoPorcentaje(pct) : 'cambia'}${c.tipo === 'regla' ? ' (puntos)' : ''}`)
    }
    const version = numero ? `la versión ${numero}` : 'la versión'
    return {
      titulo: `${tipo}${numero ? ` · versión ${numero}` : ''}`,
      detalle,
      alAprobar: `Los precios de ${version} regirán${desde ? ` desde ${diaYHora(desde)}` : ''} en toda venta nueva. Los apartados ya hechos conservan su precio.`,
      alRechazar: `${capital(version)} no regirá: quedará rechazada y se podrá corregir y volver a publicar.`,
    }
  }
  if (s.tipo === 'cortesia_masiva') {
    const cantidad = texto(r.cantidad)
    const funciones = Array.isArray(r.funciones) ? (r.funciones as Record<string, unknown>[]) : []
    const detalle: string[] = []
    if (texto(r.motivo)) detalle.push(`Motivo: ${texto(r.motivo)}`)
    for (const f of funciones) {
      const inicio = texto(f.inicia_en)
      detalle.push(`${texto(f.pelicula)}${inicio ? ` · ${diaYHora(inicio)}` : ''} · ${texto(f.asientos)} asientos`)
    }
    return {
      titulo: `${tipo}${cantidad ? ` · ${cantidad} entradas` : ''}`,
      detalle,
      alAprobar: `Se emitirán ${cantidad || 'las'} entradas de cortesía con los asientos que ya están reservados.`,
      alRechazar: 'No se emitirá ninguna cortesía y los asientos reservados volverán a estar libres.',
    }
  }
  return { titulo: tipo, detalle: [], alAprobar: 'Se aplicará lo que se pidió.', alRechazar: 'No se aplicará lo que se pidió.' }
}

const capital = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)

/** Mensaje tras resolver (solo con la respuesta del servidor; duda 293). */
export function textoResuelta(s: SolicitudAprobacion, d: Descripcion): string {
  if (s.estado === 'aprobada') return `Solicitud aprobada: ${d.titulo.toLowerCase()}. ${d.alAprobar.replace('regirán', 'rigen')}`
  if (s.estado === 'rechazada') return `Solicitud rechazada: ${d.titulo.toLowerCase()}.`
  return `La solicitud quedó ${s.estado}.`
}
