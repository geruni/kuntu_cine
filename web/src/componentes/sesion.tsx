// Sesión de la persona en la aplicación. La cookie kc_sesion no es legible (HttpOnly); kc_csrf sí:
// si no está, no hay sesión y no se pregunta al servidor.
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { api, ErrorApi, leerCookie } from '../api/cliente'
import type { Cuenta } from '../api/tipos'
import { borrarDatosLocales } from '../sin_conexion/almacen'
import { ContextoSesion } from './contextoSesion'

async function pedirCuenta(): Promise<Cuenta | null | 'sin_conexion'> {
  if (leerCookie('kc_csrf') === null) return null
  try {
    return await api.get('/api/v1/yo')
  } catch (e) {
    return e instanceof ErrorApi ? null : 'sin_conexion'
  }
}

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [cuenta, setCuenta] = useState<Cuenta | null>(null)
  const [cargando, setCargando] = useState(() => leerCookie('kc_csrf') !== null)

  const aplicar = useCallback((r: Cuenta | null | 'sin_conexion') => {
    // Sin conexión se conserva lo que había.
    if (r !== 'sin_conexion') setCuenta(r)
    setCargando(false)
  }, [])

  const recargar = useCallback(async () => aplicar(await pedirCuenta()), [aplicar])

  const salir = useCallback(async () => {
    try {
      await api.delete('/api/v1/autenticacion/sesiones/actual')
    } finally {
      // E12 §7: al cerrar sesión se borran IndexedDB y las cachés de datos.
      await borrarDatosLocales()
      setCuenta(null)
    }
  }, [])

  useEffect(() => {
    let vigente = true
    void pedirCuenta().then((r) => {
      if (vigente) aplicar(r)
    })
    return () => {
      vigente = false
    }
  }, [aplicar])

  const valor = useMemo(
    () => ({ cuenta, cargando, establecer: setCuenta, recargar, salir }),
    [cuenta, cargando, recargar, salir],
  )
  return <ContextoSesion.Provider value={valor}>{children}</ContextoSesion.Provider>
}
