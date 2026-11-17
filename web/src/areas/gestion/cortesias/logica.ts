// Cortesías (E07 §14; E09 §16; RN-20, RN-47; CB-64), sin React ni red. El cupo por función y el
// umbral de "masiva" los decide el servidor (`CUPO_CORTESIA_EXCEDIDO`, `202 REQUIERE_APROBACION`).
import type { Cortesia, RequiereAprobacion } from '../../../api/tipos'

/** E07 §14: el motivo tiene al menos 10 caracteres. */
export const MOTIVO_MINIMO = 10

export function validarCortesia(motivo: string, correo: string, asientos: number): Record<string, string> {
  const e: Record<string, string> = {}
  if (asientos === 0) e.asientos = 'Elige al menos un asiento libre en el mapa.'
  if (motivo.trim().length < MOTIVO_MINIMO) e.motivo = `Escribe el motivo con al menos ${MOTIVO_MINIMO} caracteres.`
  const c = correo.trim()
  if (c && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(c)) e.destinatario_correo = 'Escribe un correo válido, o déjalo vacío para imprimirlas.'
  return e
}

export function quedoPendiente(r: Cortesia | RequiereAprobacion): r is RequiereAprobacion {
  return (r as RequiereAprobacion).codigo === 'REQUIERE_APROBACION'
}

/** Entradas que se pueden mostrar o imprimir: las vigentes, que traen su QR. */
export const entradasConQr = (c: Pick<Cortesia, 'entradas'>) => c.entradas.filter((e) => e.estado === 'vigente' && e.token_qr)
