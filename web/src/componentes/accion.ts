// Una acción de la persona contra la API (publicar, retirar, cancelar, elegir): una sola en vuelo,
// el error para mostrarlo con E12 §6 y, ante `429 LIMITE_DE_PETICIONES`, el botón queda desactivado
// el tiempo de `Retry-After` (T-043). Nunca se reintenta sola.
import { useEffect, useRef, useState } from 'react'

import { ErrorApi } from '../api/cliente'

/**
 * `LIMITE_DE_PETICIONES` (`429`): hasta cuándo no se vuelve a intentar. Se respeta el
 * `Retry-After`; sin él, 5 s.
 */
export function esperaHasta(error: unknown, ahoraMs: number): number | null {
  if (!(error instanceof ErrorApi) || error.codigo !== 'LIMITE_DE_PETICIONES') return null
  return ahoraMs + Math.max(1, error.reintentarSeg ?? 5) * 1000
}

export type Resultado<T> = { ok: true; valor: T } | { ok: false; error: unknown }

export function useAccion() {
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [hasta, setHasta] = useState<number | null>(null)
  const enVuelo = useRef(false)

  useEffect(() => {
    if (hasta === null) return
    const t = setTimeout(() => setHasta(null), Math.max(0, hasta - Date.now()))
    return () => clearTimeout(t)
  }, [hasta])

  async function ejecutar<T>(fn: () => Promise<T>): Promise<Resultado<T>> {
    if (enVuelo.current || hasta !== null) return { ok: false, error: null }
    enVuelo.current = true
    setOcupado(true)
    setError(null)
    try {
      return { ok: true, valor: await fn() }
    } catch (e) {
      setError(e)
      const h = esperaHasta(e, Date.now())
      if (h !== null) setHasta(h)
      return { ok: false, error: e }
    } finally {
      enVuelo.current = false
      setOcupado(false)
    }
  }

  return {
    ejecutar,
    error,
    limpiar: () => setError(null),
    /** En vuelo o esperando el `Retry-After`: el botón va desactivado. */
    ocupado: ocupado || hasta !== null,
  }
}
