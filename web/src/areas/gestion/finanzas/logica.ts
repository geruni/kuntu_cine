// Lógica de las pantallas de finanzas (RF-FIN-01 a 03; E07 §14; dudas 305 a 307 y 311), sin React.
import type { Compra } from '../../../api/tipos'
import { aCentimos, fechaLima, solesDeCentimos } from '../../../componentes/formatos'

export const TIPO_DIFERENCIA: Record<string, string> = {
  pago_sin_compra: 'Cobro sin compra',
  compra_sin_pago: 'Compra sin cobro',
  monto_distinto: 'Montos distintos',
  reembolso_sin_registro: 'Reembolso que el sistema no conoce',
  reembolso_no_ejecutado: 'Reembolso que la pasarela no tiene',
}

/** E02: estados de `reembolso`. */
export const ESTADO_REEMBOLSO: Record<string, string> = {
  pendiente: 'Pendiente',
  en_proceso: 'En proceso',
  completado: 'Completado',
  pendiente_en_taquilla: 'Por cobrar en taquilla',
  requiere_revision: 'Requiere revisión',
}

/** E02: motivos de reembolso. */
export const MOTIVO_REEMBOLSO: Record<string, string> = {
  falla_post_cobro: 'Falla después del cobro',
  cancelacion_cliente: 'Cancelación del cliente',
  cancelacion_funcion: 'Función cancelada',
  manual_reclamo: 'Manual (finanzas)',
  pago_a_vendedor_reventa: 'Pago al vendedor de una reventa',
  pago_sin_compra: 'Cobro sin compra',
}

/** Ayer en Lima: el día que concilia el trabajo de las 03:00 (duda 306). */
export function ayerLima(ahora: Date): string {
  return fechaLima(new Date(Date.parse(`${fechaLima(ahora)}T12:00:00-05:00`) - 86_400_000))
}

export const esUuid = (texto: string) => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(texto.trim())

/** Lo que aún se puede devolver de una compra: lo cobrado menos lo ya reembolsado (INV-07), en céntimos. */
export function saldoReembolsable(compra: Pick<Compra, 'total' | 'reembolsos'>): number {
  // Todo reembolso cuenta, esté o no completado: así lo calcula el servidor (INV-07).
  const devuelto = compra.reembolsos.reduce((s, r) => s + aCentimos(r.monto), 0)
  return Math.max(0, aCentimos(compra.total) - devuelto)
}

/** Suma de los precios de las entradas elegidas, en céntimos (con `entrada_ids` y sin `monto`, el servidor devuelve eso). */
export function sumaEntradas(compra: Pick<Compra, 'entradas'>, ids: string[]): number {
  return compra.entradas.filter((e) => ids.includes(e.id)).reduce((s, e) => s + aCentimos(e.precio), 0)
}

export interface PedidoReembolso {
  compra_id: string
  entrada_ids?: string[]
  monto?: string
  motivo_texto: string
}

/**
 * Revisa el formulario de reembolso manual (duda 305) y arma el cuerpo. El servidor vuelve a
 * validar todo; aquí solo se evita enviar algo que seguro rechaza.
 */
export function armarReembolso(
  compraId: string,
  entradaIds: string[],
  monto: string | null | undefined,
  motivo: string,
  saldoCentimos: number,
): { cuerpo: PedidoReembolso | null; errores: { monto?: string; motivo?: string; entradas?: string } } {
  const errores: { monto?: string; motivo?: string; entradas?: string } = {}
  const motivoLimpio = motivo.trim()
  if (motivoLimpio.length < 10) errores.motivo = 'Escribe el motivo con al menos 10 caracteres.'
  if (monto === undefined) errores.monto = 'Escribe el monto como 18.50.'
  if (monto !== undefined && monto !== null) {
    const c = aCentimos(monto)
    if (c === 0) errores.monto = 'El monto debe ser mayor que cero.'
    else if (c > saldoCentimos) errores.monto = `No puede ser mayor que lo que queda por devolver (${solesDeCentimos(saldoCentimos)}).`
  }
  if (entradaIds.length === 0 && (monto === null || monto === undefined)) {
    errores.entradas = 'Elige las entradas que se anulan, o escribe un monto para un reembolso parcial.'
  }
  if (Object.keys(errores).length > 0) return { cuerpo: null, errores }
  const cuerpo: PedidoReembolso = { compra_id: compraId, motivo_texto: motivoLimpio }
  if (entradaIds.length > 0) cuerpo.entrada_ids = [...entradaIds].sort()
  if (monto) cuerpo.monto = monto
  return { cuerpo, errores }
}

/** Firma del cuerpo: la clave de idempotencia cambia solo si cambia lo que se pide (E03 §7.5). */
export const firmaReembolso = (c: PedidoReembolso) => JSON.stringify([c.compra_id, c.entrada_ids ?? [], c.monto ?? null, c.motivo_texto])

export const TIPOS_REPORTE = [
  { valor: 'ventas', texto: 'Ventas', ayuda: 'una fila por compra completada, por fecha de compra' },
  { valor: 'reembolsos', texto: 'Reembolsos', ayuda: 'una fila por reembolso, por fecha de solicitud' },
  { valor: 'cortesias', texto: 'Cortesías', ayuda: 'una fila por cortesía, por fecha de solicitud' },
] as const

export type TipoReporte = (typeof TIPOS_REPORTE)[number]['valor']

/** `kuntur-ventas-2026-11-01-a-2026-11-30.csv` si el servidor no sugiere nombre. */
export function nombreReporte(tipo: string, desde: string, hasta: string): string {
  return `kuntur-${tipo}-${desde || 'inicio'}-a-${hasta || 'hoy'}.csv`
}
