// Área `taquilla` (E03 §10). Sus pantallas llegan en tareas posteriores de G01; hasta entonces
// solo se carga bajo demanda y lleva de vuelta a la cartelera.
import { Link } from 'react-router'

import { Titulo } from '../../componentes/Titulo'

export function Area() {
  return (
    <main id="principal" className="contenido">
      <Titulo texto="Taquilla">Taquilla</Titulo>
      <p>Esta área de Kuntur Cines todavía no está disponible. Aquí estará la venta en taquilla.</p>
      <p>
        <Link to="/">Ir a la cartelera</Link>
      </p>
    </main>
  )
}
