// Área `gestion` (E03 §10, E12 §3). Sus pantallas se cargan bajo demanda (rutas.tsx); la portada
// (`/gestion`) va aparte, en Portada.tsx. Aforo (T-035) y, desde T-045, catálogo, funciones y
// bloqueos, cortesías, precios, tipos de entrada, parámetros, preventas y aprobaciones. Cada pantalla
// es su propio trozo: las de mapa (bloqueos, cortesías) traen el mapa de T-020 y el QR.
import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router'

import { Esqueleto } from '../../componentes/Estados'
import { MarcoPersonal } from '../../componentes/personal/Marco'
import { AccesoPersonal } from '../../componentes/personal/AccesoPersonal'
import { Aforo } from './aforo/Aforo'
import { PantallaGestion } from './comun/Pantalla'

const Versiones = lazy(() => import('./precios/Versiones'))
const EditorVersion = lazy(() => import('./precios/Editor'))
const TiposEntrada = lazy(() => import('./precios/TiposEntrada'))
const Parametros = lazy(() => import('./parametros/Parametros'))
const Aprobaciones = lazy(() => import('./aprobaciones/Aprobaciones'))
const Preventas = lazy(() => import('./preventas/Preventas'))
const Funciones = lazy(() => import('./catalogo/Funciones'))
const Bloqueos = lazy(() => import('./catalogo/Bloqueos'))
const Peliculas = lazy(() => import('./catalogo/Peliculas'))
const Salas = lazy(() => import('./catalogo/Salas'))
const Cortesias = lazy(() => import('./cortesias/Cortesias'))

function Con({ children }: { children: ReactNode }) {
  return (
    <PantallaGestion>
      <Suspense fallback={<Esqueleto filas={2} />}>{children}</Suspense>
    </PantallaGestion>
  )
}

export function Area() {
  return (
    <Routes>
      <Route
        path="aforo"
        element={
          <MarcoPersonal area="Gestión" ancho>
            <AccesoPersonal area="Gestión">
              <Aforo />
            </AccesoPersonal>
          </MarcoPersonal>
        }
      />
      <Route path="precios" element={<Con><Versiones /></Con>} />
      <Route path="precios/:id" element={<Con><EditorVersion /></Con>} />
      <Route path="tipos-entrada" element={<Con><TiposEntrada /></Con>} />
      <Route path="parametros" element={<Con><Parametros /></Con>} />
      <Route path="aprobaciones" element={<Con><Aprobaciones /></Con>} />
      <Route path="preventas" element={<Con><Preventas /></Con>} />
      <Route path="funciones" element={<Con><Funciones /></Con>} />
      <Route path="funciones/:id/bloqueos" element={<Con><Bloqueos /></Con>} />
      <Route path="peliculas" element={<Con><Peliculas /></Con>} />
      <Route path="salas" element={<Con><Salas /></Con>} />
      <Route path="cortesias" element={<Con><Cortesias /></Con>} />
      <Route path="*" element={<Navigate to="/gestion" replace />} />
    </Routes>
  )
}
