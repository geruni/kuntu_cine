import { createContext, useContext } from 'react'

import type { Cuenta } from '../api/tipos'

export interface ValorSesion {
  cuenta: Cuenta | null
  cargando: boolean
  /** Hay sesión guardada (cookie kc_csrf) pero no se pudo confirmar: sin conexión (E12 §7). */
  sinConexion: boolean
  establecer: (cuenta: Cuenta | null) => void
  recargar: () => Promise<void>
  salir: () => Promise<void>
}

export const ContextoSesion = createContext<ValorSesion | null>(null)

export function useSesion(): ValorSesion {
  const valor = useContext(ContextoSesion)
  if (!valor) throw new Error('useSesion fuera de ProveedorSesion')
  return valor
}
