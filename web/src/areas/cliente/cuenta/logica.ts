// Lógica de "Mi cuenta" (T-051), sin React ni red, para probarla con Vitest.
import type { SesionAbierta } from '../../../api/tipos'
import { fechaLima } from '../../../componentes/formatos'

export function nombreDispositivo(dispositivo: string | null): string {
  return dispositivo?.trim() || 'Un dispositivo sin nombre'
}

/** La actual primero; las demás, de la usada más recientemente a la más antigua. */
export function ordenarSesiones(sesiones: SesionAbierta[]): SesionAbierta[] {
  return [...sesiones].sort((a, b) => {
    if (a.actual !== b.actual) return a.actual ? -1 : 1
    return Date.parse(b.ultimo_uso_en) - Date.parse(a.ultimo_uso_en)
  })
}

/** El código de acceso de 6 cifras (E07 §3), sin espacios ni guiones; `null` si no lo es. */
export function codigoDeAcceso(texto: string): string | null {
  const limpio = texto.replace(/[\s-]/g, '')
  return /^\d{6}$/.test(limpio) ? limpio : null
}

/**
 * Nombre del archivo de "Descargar mis datos": el que sugiere el servidor (duda 330:
 * `kuntur-mis-datos-<fecha>.json`) o, si no vino, el mismo armado con el día de Lima.
 */
export function nombreArchivoDatos(sugerido: string | null, ahora: Date): string {
  return sugerido ?? `kuntur-mis-datos-${fechaLima(ahora)}.json`
}

/** Qué se conserva al borrar la cuenta y por qué (E10 §7.2; E12 §11; RN-45). */
export const SE_CONSERVA = [
  'Los comprobantes de pago (boletas y facturas), por obligación tributaria: la ley exige guardarlos durante el plazo de SUNAT.',
  'Tus compras y entradas pasadas, sin tu nombre, tu correo ni tu documento: solo sirven para cuadrar las cuentas del cine.',
  'Los reclamos que presentaste en el Libro de Reclamaciones, durante el plazo legal del reclamo.',
  'La constancia de los consentimientos que diste (términos, privacidad y marketing), para probar lo que aceptaste.',
] as const

/** Qué se borra (E10 §7.2). */
export const SE_BORRA = [
  'Tu nombre, tu correo, tu DNI y tu teléfono.',
  'Tus sesiones abiertas, tus llaves de acceso y tus notificaciones.',
] as const
