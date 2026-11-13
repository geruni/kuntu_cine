// Una pantalla que usa operaciones con sesión (según x-kc-acceso de openapi.json) manda a ingresar
// a quien no la tiene y luego lo trae de vuelta.
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import type { Operacion } from '../api/acceso'
import { useSesion } from './contextoSesion'
import { Esqueleto } from './Estados'
import { exigeSesion } from './sesionRequerida'

export function ExigeSesion({ operaciones, children }: { operaciones: readonly Operacion[]; children: ReactNode }) {
  const { cuenta, cargando } = useSesion()
  const ubicacion = useLocation()
  if (!exigeSesion(operaciones)) return children
  if (cargando) return <Esqueleto filas={2} />
  if (!cuenta) {
    const volver = encodeURIComponent(ubicacion.pathname + ubicacion.search)
    return <Navigate to={`/ingresar?volver=${volver}`} replace />
  }
  return children
}
