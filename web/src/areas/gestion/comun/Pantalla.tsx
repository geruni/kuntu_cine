// Marco de cada pantalla de gestión (T-045): el encabezado del personal, el ingreso con segundo
// factor y la navegación entre pantallas. Qué puede abrir cada rol lo decide el servidor: aquí se
// enlaza todo, y una pantalla sin permiso muestra el mensaje de `SIN_PERMISO` (CLAUDE.md: no se
// comparan roles a mano).
import './gestion.css'

import type { ReactNode } from 'react'
import { NavLink } from 'react-router'

import { AccesoPersonal } from '../../../componentes/personal/AccesoPersonal'
import { MarcoPersonal } from '../../../componentes/personal/Marco'
import { PANTALLAS_GESTION } from './pantallas'


/**
 * Sin lista (`<ul>`): los enlaces van sueltos dentro del `<nav>`, para que una fila o un elemento de
 * lista de la pantalla ("Cambio de precios") no se confunda con el enlace "Precios".
 */
export function NavegacionGestion() {
  return (
    <nav aria-label="Pantallas de gestión" className="nav-gestion no-imprimir">
      <NavLink to="/gestion" end>
        Inicio
      </NavLink>
      {PANTALLAS_GESTION.map((p) => (
        <NavLink key={p.ruta} to={`/gestion/${p.ruta}`}>
          {p.nombre}
        </NavLink>
      ))}
    </nav>
  )
}

export function PantallaGestion({ children }: { children: ReactNode }) {
  return (
    <MarcoPersonal area="Gestión" ancho>
      <AccesoPersonal area="Gestión">
        <NavegacionGestion />
        <div className="seccion pantalla-gestion">{children}</div>
      </AccesoPersonal>
    </MarcoPersonal>
  )
}
