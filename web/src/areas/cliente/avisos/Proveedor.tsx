// Proveedor de los avisos (ver contexto.ts). Con sesión, pide el contador al cambiar de pantalla. El
// canal en vivo de la cuenta se abre solo en /notificaciones: E08 §3 da 3 conexiones por sesión y
// las pantallas de asientos y de confirmación abren la suya; fuera de la bandeja basta con el
// contador de cada pantalla. La verdad la da la instantánea HTTP; el canal solo la adelanta.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'

import { api } from '../../../api/cliente'
import { CanalesEnVivo } from '../../../api/sse'
import { useSesion } from '../../../componentes/contextoSesion'
import { ContextoAvisos } from './contexto'

export function ProveedorAvisos({ children }: { children: ReactNode }) {
  const { cuenta } = useSesion()
  const cuentaId = cuenta?.id ?? null
  const { pathname } = useLocation()
  const enBandeja = pathname.startsWith('/notificaciones')
  const [estado, setEstado] = useState<{ cuentaId: string; noLeidas: number } | null>(null)
  const [vuelta, setVuelta] = useState(0)

  const refrescar = useCallback(() => setVuelta((v) => v + 1), [])

  useEffect(() => {
    if (!cuentaId) return
    let vigente = true
    const control = new AbortController()
    void api
      .get('/api/v1/yo/notificaciones', { consulta: { limite: 1 }, senal: control.signal })
      .then((b) => {
        if (vigente) setEstado({ cuentaId, noLeidas: b.no_leidas })
      })
      .catch(() => undefined) // Sin contador no se muestra la marca; la bandeja tiene su propio error.
    return () => {
      vigente = false
      control.abort()
    }
  }, [cuentaId, vuelta, pathname])

  useEffect(() => {
    if (!cuentaId || !enBandeja) return
    const vivo = new CanalesEnVivo({
      canales: [`cuenta:${cuentaId}`],
      // Al (re)conectar se pudo perder un aviso: se vuelve a pedir todo.
      instantanea: async () => refrescar(),
      alMensaje: (m) => {
        if (m.tipo === 'notificacion.nueva') refrescar()
      },
    })
    vivo.abrir()
    return () => vivo.cerrar()
  }, [cuentaId, enBandeja, refrescar])

  const valor = useMemo(
    () => ({ noLeidas: estado && estado.cuentaId === cuentaId ? estado.noLeidas : null, vuelta, refrescar }),
    [estado, cuentaId, vuelta, refrescar],
  )
  return <ContextoAvisos.Provider value={valor}>{children}</ContextoAvisos.Provider>
}
