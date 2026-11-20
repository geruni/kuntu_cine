// Portada de `/gestion` (E12 §3): solo enlaces, sin datos. No se carga bajo demanda, para que se
// vea apenas abre la página; cada pantalla enlazada sí se carga bajo demanda y pide ingresar con
// segundo factor (AccesoPersonal). Con la sesión del personal ya confirmada, solo quedan las
// pantallas que su rol puede abrir (comun/pantallas.ts, T-051); el servidor vuelve a comprobarlo.
import { Link } from 'react-router'

import { useSesion } from '../../componentes/contextoSesion'
import { MarcoPersonal } from '../../componentes/personal/Marco'
import { Titulo } from '../../componentes/Titulo'
import { pantallasDe } from './comun/pantallas'

export function PortadaGestion() {
  const { cuenta } = useSesion()
  const pantallas = pantallasDe(cuenta)
  return (
    <MarcoPersonal area="Gestión" ancho>
      <div className="seccion">
        <Titulo texto="Gestión">Gestión</Titulo>
        <nav aria-labelledby="titulo-pantallas">
          <h2 id="titulo-pantallas">Pantallas</h2>
          <ul className="lista-gestion">
            {pantallas.map((p) => (
              <li key={p.ruta}>
                <Link to={`/gestion/${p.ruta}`}>{p.nombre}</Link>
                <span className="meta"> · {p.descripcion}</span>
              </li>
            ))}
          </ul>
        </nav>
        {cuenta?.tipo === 'personal' && pantallas.length === 0 ? (
          <p className="meta">Tu rol no tiene pantallas de gestión. Si crees que debería, pide a TI que revise tu cuenta.</p>
        ) : (
          <p className="meta">
            {cuenta?.tipo === 'personal'
              ? 'Ves solo las pantallas que tu rol puede abrir.'
              : 'Al ingresar verás solo las pantallas que tu rol puede abrir.'}
          </p>
        )}
      </div>
    </MarcoPersonal>
  )
}
