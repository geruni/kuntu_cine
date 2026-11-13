// Carga de datos con los estados de E12 §3: cargando, listo (o vacío) y error con reintento.
import { useCallback, useEffect, useState } from 'react'

export type Carga<T> =
  | { estado: 'cargando' }
  | { estado: 'listo'; datos: T }
  | { estado: 'error'; error: unknown }

const CARGANDO = { estado: 'cargando' } as const

export function useDatos<T>(cargar: (senal: AbortSignal) => Promise<T>, dependencias: readonly unknown[]) {
  const [vuelta, setVuelta] = useState(0)
  // El resultado lleva la clave de lo que se pidió: si las dependencias cambian, lo anterior ya
  // no vale y la pantalla vuelve a "cargando" sin un setState dentro del efecto.
  const clave = JSON.stringify([...dependencias, vuelta])
  const [resultado, setResultado] = useState<{ clave: string; carga: Carga<T> } | null>(null)

  useEffect(() => {
    const control = new AbortController()
    cargar(control.signal).then(
      (datos) => {
        if (!control.signal.aborted) setResultado({ clave, carga: { estado: 'listo', datos } })
      },
      (error: unknown) => {
        if (!control.signal.aborted) setResultado({ clave, carga: { estado: 'error', error } })
      },
    )
    return () => control.abort()
    // `cargar` cambia en cada render; se recarga solo cuando cambia la clave.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave])

  const reintentar = useCallback(() => setVuelta((v) => v + 1), [])
  const carga: Carga<T> = resultado?.clave === clave ? resultado.carga : CARGANDO
  return { carga, reintentar }
}
