// Secciones de "Mi cuenta" (E12 §3): datos y llaves, sesiones, privacidad. Enlaces sueltos dentro
// del <nav> (sin lista), como la navegación de gestión: así no se cuentan como elementos de lista
// de la pantalla. Va antes del contenido: el enlace "Privacidad" aparece antes que la "Política de
// privacidad" del pie.
import './cuenta.css'

import { NavLink } from 'react-router'

export function NavCuenta() {
  return (
    <nav aria-label="Secciones de mi cuenta" className="nav-cuenta">
      <NavLink to="/cuenta" end>
        Datos y llaves
      </NavLink>
      <NavLink to="/cuenta/sesiones">Sesiones</NavLink>
      <NavLink to="/cuenta/privacidad">Privacidad</NavLink>
    </nav>
  )
}
