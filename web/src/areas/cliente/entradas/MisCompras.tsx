// Historial de compras (RF-CLI-11): `GET /yo/compras`, de la más reciente a la más antigua,
// paginado con cursor. Cada compra abre su detalle (la misma pantalla del paso 5).
import '../compra/compra.css'

import { useState } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { Compra } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { ESTADO_EN_PALABRAS, vistaCompra } from '../compra/logica'

const OPERACIONES = ['GET /api/v1/yo/compras'] as const

export function MisCompras() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <Historial />
    </ExigeSesion>
  )
}

function Historial() {
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/yo/compras', { senal }), [])
  const [mas, setMas] = useState<Compra[]>([])
  const [cursor, setCursor] = useState<string | null | undefined>(undefined)
  const [pidiendo, setPidiendo] = useState(false)
  const [errorMas, setErrorMas] = useState<unknown>(null)

  const cabecera = (
    <>
      <p className="meta">
        <Link to="/entradas">‹ Mis entradas</Link>
      </p>
      <Titulo texto="Historial de compras">Historial de compras</Titulo>
    </>
  )
  if (carga.estado === 'cargando') {
    return (
      <>
        {cabecera}
        <Esqueleto filas={3} etiqueta="Cargando tus compras" />
      </>
    )
  }
  if (carga.estado === 'error') {
    return (
      <>
        {cabecera}
        <ErrorConReintento error={carga.error} reintentar={reintentar} />
      </>
    )
  }
  const compras = [...carga.datos.items, ...mas]
  const siguiente = cursor === undefined ? carga.datos.cursor_siguiente : cursor

  async function verMas() {
    if (!siguiente || pidiendo) return
    setPidiendo(true)
    setErrorMas(null)
    try {
      const r = await api.get('/api/v1/yo/compras', { consulta: { cursor: siguiente } })
      setMas((m) => [...m, ...r.items])
      setCursor(r.cursor_siguiente)
    } catch (e) {
      setErrorMas(e)
    } finally {
      setPidiendo(false)
    }
  }

  return (
    <>
      {cabecera}
      {compras.length === 0 ? (
        <Vacio titulo="Aún no tienes compras">
          <Link to="/" className="boton">
            Ver la cartelera
          </Link>
        </Vacio>
      ) : (
        <ul className="lista-compras">
          {compras.map((c) => {
            const f = 'pelicula' in c.funcion ? c.funcion : null
            return (
              <li key={c.id}>
                <Link to={`/compra/${c.id}`} className="tarjeta-compra">
                  <strong>{f ? f.pelicula.titulo : `Compra ${c.codigo}`}</strong>
                  {f && (
                    <span className="meta">
                      {diaYHora(f.inicia_en)} · {f.sede.nombre}
                    </span>
                  )}
                  <span>
                    {c.codigo} · {c.items.length === 1 ? '1 entrada' : `${c.items.length} entradas`} ·{' '}
                    <span className="precio">{soles(c.total)}</span>
                  </span>
                  <span className={`estado-compra ${c.estado}`}>{ESTADO_EN_PALABRAS[vistaCompra(c)]}</span>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      {errorMas !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(errorMas)}</p>
        </div>
      )}
      {siguiente && (
        <button type="button" className="boton secundario" onClick={verMas} disabled={pidiendo}>
          {pidiendo ? 'Cargando…' : 'Ver compras anteriores'}
        </button>
      )}
    </>
  )
}
