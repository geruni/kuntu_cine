// Marco de cada pantalla de gestión (T-045): el encabezado del personal, el ingreso con segundo
// factor y la navegación entre pantallas. Desde T-051 solo se enlazan las pantallas que la cuenta
// puede abrir según sus permisos (comun/pantallas.ts; no se comparan roles a mano). Si alguien
// llega a una sin permiso escribiendo la dirección, el servidor responde `SIN_PERMISO` y la
// pantalla muestra ese mensaje.
import './gestion.css'

import type { ReactNode } from 'react'
import { NavLink } from 'react-router'

import { AccesoPersonal } from '../../../componentes/personal/AccesoPersonal'
import { useSesion } from '../../../componentes/contextoSesion'
import { MarcoPersonal } from '../../../componentes/personal/Marco'
import { pantallasDe } from './pantallas'


/**
 * Sin lista (`<ul>`): los enlaces van sueltos dentro del `<nav>`, para que una fila o un elemento de
 * lista de la pantalla ("Cambio de precios") no se confunda con el enlace "Precios".
 */
export function NavegacionGestion() {
  const { cuenta } = useSesion()
  return (
    <nav aria-label="Pantallas de gestión" className="nav-gestion no-imprimir">
      <NavLink to="/gestion" end>
        Inicio
      </NavLink>
      {pantallasDe(cuenta).map((p) => (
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
