// Marco de "Mi cuenta" (E12 §3): título y secciones (datos y llaves, sesiones, privacidad). Va en el
// paquete inicial y no como ruta bajo demanda: así, al pulsar "Hola, …", el título y las secciones
// aparecen enseguida (React Router espera los trozos de las rutas `lazy` antes de cambiar de
// pantalla) y solo el contenido de cada sección se carga después, con su esqueleto.
import { lazy, Suspense } from 'react'
import { Outlet, useLocation } from 'react-router'

import { Esqueleto } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { NavCuenta } from './NavCuenta'

const SECCIONES: Record<string, string> = {
  '/cuenta/sesiones': 'Sesiones',
  '/cuenta/privacidad': 'Privacidad',
}

export function MarcoCuenta() {
  const { pathname } = useLocation()
  const seccion = SECCIONES[pathname.replace(/\/$/, '')]
  return (
    <>
      <Titulo texto={seccion ? `${seccion} · Mi cuenta` : 'Mi cuenta'}>Mi cuenta</Titulo>
      <NavCuenta />
      <Suspense fallback={<Esqueleto filas={2} etiqueta="Cargando" />}>
        <Outlet />
      </Suspense>
    </>
  )
}

export const DatosCuenta = lazy(async () => ({ default: (await import('../Cuenta')).Cuenta }))
export const SesionesCuenta = lazy(async () => ({ default: (await import('./Sesiones')).Sesiones }))
export const PrivacidadCuenta = lazy(async () => ({ default: (await import('./Privacidad')).Privacidad }))
