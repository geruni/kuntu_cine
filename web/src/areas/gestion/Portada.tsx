// Portada de `/gestion` (E12 §3): solo enlaces, sin datos. No se carga bajo demanda ni espera a la
// sesión, para que se vea apenas abre la página; cada pantalla enlazada sí se carga bajo demanda y
// pide ingresar con segundo factor (AccesoPersonal). Qué puede abrir cada rol lo decide el servidor.
import { Link } from 'react-router'

import { MarcoPersonal } from '../../componentes/personal/Marco'
import { Titulo } from '../../componentes/Titulo'
import { PANTALLAS_GESTION } from './comun/pantallas'

export function PortadaGestion() {
  return (
    <MarcoPersonal area="Gestión" ancho>
      <div className="seccion">
        <Titulo texto="Gestión">Gestión</Titulo>
        <nav aria-labelledby="titulo-pantallas">
          <h2 id="titulo-pantallas">Pantallas</h2>
          <ul className="lista-gestion">
            {PANTALLAS_GESTION.map((p) => (
              <li key={p.ruta}>
                <Link to={`/gestion/${p.ruta}`}>{p.nombre}</Link>
                <span className="meta"> · {p.descripcion}</span>
              </li>
            ))}
          </ul>
        </nav>
        <p className="meta">
          Cada pantalla muestra solo lo que tu rol puede hacer. El panel, la conciliación, los reportes, la auditoría, el
          personal, las alertas antifraude y los reclamos todavía no están disponibles.
        </p>
      </div>
    </MarcoPersonal>
  )
}
