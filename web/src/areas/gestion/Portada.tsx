// Portada de `/gestion` (E12 §3): solo enlaces, sin datos. No se carga bajo demanda ni espera a la
// sesión, para que se vea apenas abre la página; cada pantalla enlazada sí se carga bajo demanda y
// pide ingresar con segundo factor (AccesoPersonal). Qué puede abrir cada rol lo decide el servidor.
import { Link } from 'react-router'

import { MarcoPersonal } from '../../componentes/personal/Marco'
import { Titulo } from '../../componentes/Titulo'

export function PortadaGestion() {
  return (
    <MarcoPersonal area="Gestión" ancho>
      <div className="seccion">
        <Titulo texto="Gestión">Gestión</Titulo>
        <nav aria-labelledby="titulo-pantallas">
          <h2 id="titulo-pantallas">Pantallas</h2>
          <ul className="lista-gestion">
            <li>
              <Link to="/gestion/aforo">Aforo</Link>
              <span className="meta"> · personas dentro de cada sala en vivo, alertas y estado de los lectores de la puerta</span>
            </li>
          </ul>
        </nav>
        <p className="meta">Las demás pantallas de gestión (catálogo, precios, finanzas, reportes…) todavía no están disponibles.</p>
      </div>
    </MarcoPersonal>
  )
}
