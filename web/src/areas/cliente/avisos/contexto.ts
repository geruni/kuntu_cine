// Avisos de la bandeja (RF-CLI-14; E08 §2 regla 2): cuántos hay sin leer y una "vuelta" que sube
// cada vez que llega `notificacion.nueva`, para que la pantalla de notificaciones vuelva a pedir la
// lista sin recargar. Un solo canal `cuenta:<id>` para todo el marco: E08 §3 permite 3 conexiones
// por sesión y las pantallas de asientos y de confirmación usan otras.
import { createContext, useContext } from 'react'

export interface ValorAvisos {
  /** `null` mientras no se sabe (sin sesión o cargando). */
  noLeidas: number | null
  vuelta: number
  /** Vuelve a pedir el contador y avisa a la bandeja (p. ej. tras marcar una como leída). */
  refrescar: () => void
}

const SIN_AVISOS: ValorAvisos = { noLeidas: null, vuelta: 0, refrescar: () => undefined }

export const ContextoAvisos = createContext<ValorAvisos>(SIN_AVISOS)

export function useAvisos(): ValorAvisos {
  return useContext(ContextoAvisos)
}

/** "Notificaciones, 2 sin leer": empieza con el texto visible del enlace (WCAG 2.5.3). */
export function nombreEnlaceAvisos(noLeidas: number | null): string {
  if (!noLeidas) return 'Notificaciones'
  return `Notificaciones, ${noLeidas} sin leer`
}

/** Lo que se muestra en la marca del enlace: hasta 99, después "99+". */
export function contadorVisible(noLeidas: number | null): string | null {
  if (!noLeidas || noLeidas < 1) return null
  return noLeidas > 99 ? '99+' : String(noLeidas)
}

export const POR_PAGINA = 50
export const MAXIMO = 200 // E07 §1

/** Cuántos avisos pedir: lo que ya se veía (para no perder lo cargado con "Ver más"), hasta 200. */
export function limiteDeBandeja(cargados: number): number {
  return Math.min(MAXIMO, Math.max(POR_PAGINA, cargados))
}
