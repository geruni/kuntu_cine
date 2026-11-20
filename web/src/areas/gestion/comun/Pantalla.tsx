// Marco de cada pantalla de gestión (T-045): el encabezado del personal, el ingreso con segundo
// factor y el índice de pantallas. Desde T-051 solo se enlazan las pantallas que la cuenta puede
// abrir según sus permisos (comun/pantallas.ts; no se comparan roles a mano). Si alguien llega a una
// sin permiso escribiendo la dirección, el servidor responde `SIN_PERMISO` y la pantalla lo muestra.
//
// En pantallas anchas el índice es una columna lateral fija, agrupada por tema; en angostas, una
// franja que se desliza bajo el encabezado. Nunca se esconde tras un botón: los enlaces están
// siempre a un toque.
import './gestion.css'

import { useEffect, useRef, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router'

import { api } from '../../../api/cliente'
import { AccesoPersonal } from '../../../componentes/personal/AccesoPersonal'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { MarcoPersonal } from '../../../componentes/personal/Marco'
import { IconoPantalla } from './Iconos'
import { GRUPOS_GESTION, nombreDeRol, pantallaDeRuta, pantallasDe } from './pantallas'

/** Nombre de la sede de la cuenta, o null si el rol cubre todas. */
function useNombreSede(sedeId: string | null | undefined): string | null {
  const { carga } = useDatos(
    (senal) => (sedeId ? api.get('/api/v1/sedes', { senal }) : Promise.resolve({ items: [] })),
    [sedeId],
  )
  if (!sedeId || carga.estado !== 'listo') return null
  return carga.datos.items.find((s) => s.id === sedeId)?.nombre ?? null
}

/**
 * Sin listas (`<ul>`): los enlaces van sueltos dentro del `<nav>`, para que una fila o un elemento
 * de lista de la pantalla ("Cambio de precios") no se confunda con el enlace "Precios". Los grupos
 * son `role="group"` con su nombre, así el lector de pantalla los anuncia.
 */
export function NavegacionGestion() {
  const { cuenta } = useSesion()
  const pantallas = pantallasDe(cuenta)
  const sede = useNombreSede(cuenta?.tipo === 'personal' ? cuenta.sede_id : null)
  const nav = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  // En la franja del celular, la pantalla actual queda a la vista (solo se mueve la franja, no la
  // página). En la columna lateral no hay desplazamiento horizontal y esto no hace nada.
  useEffect(() => {
    const el = nav.current
    const actual = el?.querySelector<HTMLElement>('[aria-current="page"]')
    if (!el || !actual || el.scrollWidth <= el.clientWidth) return
    el.scrollLeft = actual.offsetLeft - el.offsetLeft - 12
  }, [pathname, pantallas.length])
  return (
    <aside className="lateral-gestion no-imprimir">
      {cuenta?.tipo === 'personal' && (
        <div className="cuenta-lateral-gestion">
          <span className="avatar-gestion" aria-hidden="true">
            {iniciales(cuenta.nombre)}
          </span>
          <span className="cuenta-datos-gestion">
            <strong>{cuenta.nombre}</strong>
            <span>
              {nombreDeRol(cuenta.rol)}
              {cuenta.sede_id ? (sede ? ` · ${sede}` : '') : ' · Todas las sedes'}
            </span>
          </span>
        </div>
      )}
      <nav ref={nav} aria-label="Pantallas de gestión" className="nav-gestion">
        <NavLink to="/gestion" end className="enlace-lateral-gestion">
          <IconoPantalla ruta="inicio" />
          <span>Inicio</span>
        </NavLink>
        {GRUPOS_GESTION.map((grupo) => {
          const suyas = pantallas.filter((p) => p.grupo === grupo)
          if (suyas.length === 0) return null
          const id = `grupo-gestion-${grupo.replace(/\W+/g, '-').toLowerCase()}`
          return (
            <div key={grupo} role="group" aria-labelledby={id} className="grupo-lateral-gestion">
              <span id={id} className="titulo-grupo-gestion">
                {grupo}
              </span>
              {suyas.map((p) => (
                <NavLink key={p.ruta} to={`/gestion/${p.ruta}`} className="enlace-lateral-gestion">
                  <IconoPantalla ruta={p.ruta} />
                  <span>{p.nombre}</span>
                </NavLink>
              ))}
            </div>
          )
        })}
      </nav>
    </aside>
  )
}

function iniciales(nombre: string): string {
  const partes = nombre.trim().split(/\s+/)
  return ((partes[0]?.[0] ?? '') + (partes[1]?.[0] ?? '')).toUpperCase()
}

/** Dónde estoy: el grupo de la pantalla, encima del título. */
function Miga() {
  const { pathname } = useLocation()
  const p = pantallaDeRuta(pathname)
  if (!p) return null
  return (
    <p className="miga-gestion">
      <IconoPantalla ruta={p.ruta} tamano={16} />
      {p.grupo}
    </p>
  )
}

export function PantallaGestion({ children }: { children: ReactNode }) {
  return (
    <MarcoPersonal area="Gestión" ancho>
      <AccesoPersonal area="Gestión">
        <div className="marco-gestion">
          <NavegacionGestion />
          <div className="seccion pantalla-gestion">
            <Miga />
            {children}
          </div>
        </div>
      </AccesoPersonal>
    </MarcoPersonal>
  )
}
