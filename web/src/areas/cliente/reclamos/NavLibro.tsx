// Las dos pantallas del Libro de Reclamaciones: presentar y seguimiento (E12 §3).
import { NavLink } from 'react-router'

export function NavLibro() {
  return (
    <nav aria-label="Libro de Reclamaciones" className="nav-reclamos">
      <NavLink to="/libro-reclamaciones" end>
        Presentar un reclamo
      </NavLink>
      <NavLink to="/libro-reclamaciones/seguimiento">Seguimiento</NavLink>
    </nav>
  )
}
