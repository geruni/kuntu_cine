// Estados de toda pantalla (E12 §3): cargando (esqueleto), vacío (texto y acción) y error
// (mensaje de E12 §6 y botón de reintentar).
import type { ReactNode } from 'react'

import { mensajeDeError } from './errores'

export function Esqueleto({ filas = 3, etiqueta = 'Cargando' }: { filas?: number; etiqueta?: string }) {
  return (
    <div role="status" aria-live="polite" className="seccion">
      <span className="solo-lectores">{etiqueta}…</span>
      {Array.from({ length: filas }, (_, i) => (
        <div key={i} className="esqueleto" style={{ height: 96 }} aria-hidden="true" />
      ))}
    </div>
  )
}

export function Vacio({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="vacio">
      <h2>{titulo}</h2>
      {children}
    </div>
  )
}

export function ErrorConReintento({ error, reintentar }: { error: unknown; reintentar: () => void }) {
  return (
    <div className="estado-error" role="alert">
      <p>{mensajeDeError(error)}</p>
      <button type="button" className="boton" onClick={reintentar}>
        Reintentar
      </button>
    </div>
  )
}
