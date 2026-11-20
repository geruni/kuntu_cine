// Portada de `/gestion` (E12 §3): accesos a las pantallas, agrupados como en el índice lateral. Con
// la sesión del personal confirmada, solo quedan las pantallas que su rol puede abrir
// (comun/pantallas.ts, T-051); el servidor vuelve a comprobarlo. Se carga bajo demanda con el resto
// del área, para no pesar en el paquete inicial del cliente.
//
// Cada tarjeta es un enlace cuyo nombre incluye la descripción ("Reclamos Libro de…"): así el único
// enlace llamado solo "Reclamos" es el del índice, y no hay dos con el mismo nombre en la página.
import { Link } from 'react-router'

import { useSesion } from '../../componentes/contextoSesion'
import { Titulo } from '../../componentes/Titulo'
import { IconoPantalla } from './comun/Iconos'
import { PantallaGestion } from './comun/Pantalla'
import { GRUPOS_GESTION, nombreDeRol, pantallasDe } from './comun/pantallas'

function saludo(ahora: Date): string {
  const h = Number(new Intl.DateTimeFormat('es-PE', { hour: 'numeric', hourCycle: 'h23', timeZone: 'America/Lima' }).format(ahora))
  if (h < 12) return 'Buenos días'
  if (h < 19) return 'Buenas tardes'
  return 'Buenas noches'
}

function Contenido() {
  const { cuenta } = useSesion()
  const pantallas = pantallasDe(cuenta)
  const nombre = cuenta?.tipo === 'personal' ? cuenta.nombre : null
  return (
    <>
      <div className="cabecera-portada-gestion">
        <Titulo texto="Gestión">{nombre ? `${saludo(new Date())}, ${nombre}` : 'Gestión'}</Titulo>
        <p className="meta">
          {cuenta?.tipo === 'personal'
            ? `${nombreDeRol(cuenta.rol)} · tienes ${pantallas.length === 1 ? '1 pantalla' : `${pantallas.length} pantallas`} a tu cargo.`
            : 'Al ingresar verás solo las pantallas que tu rol puede abrir.'}
        </p>
      </div>

      {cuenta?.tipo === 'personal' && pantallas.length === 0 && (
        <p className="alerta info">Tu rol no tiene pantallas de gestión. Si crees que debería, pide a TI que revise tu cuenta.</p>
      )}

      {GRUPOS_GESTION.map((grupo) => {
        const suyas = pantallas.filter((p) => p.grupo === grupo)
        if (suyas.length === 0) return null
        const id = `portada-${grupo.replace(/\W+/g, '-').toLowerCase()}`
        return (
          <div key={grupo} className="grupo-portada-gestion" role="group" aria-labelledby={id}>
            <h2 id={id}>{grupo}</h2>
            <div className="accesos-gestion">
              {suyas.map((p) => (
                <Link key={p.ruta} to={`/gestion/${p.ruta}`} className="acceso-gestion">
                  <span className="acceso-icono-gestion">
                    <IconoPantalla ruta={p.ruta} tamano={22} />
                  </span>
                  <span className="acceso-texto-gestion">
                    <strong>{p.nombre}</strong>
                    <span>{capital(p.descripcion)}</span>
                  </span>
                </Link>
              ))}
            </div>
          </div>
        )
      })}
    </>
  )
}

const capital = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)

export function PortadaGestion() {
  return (
    <PantallaGestion>
      <Contenido />
    </PantallaGestion>
  )
}
