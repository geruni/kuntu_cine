// Mis ofertas de reventa (E12 §3 "Reventa: mis ofertas"; RF-CLI-15). `GET /yo/reventas`, las más
// recientes primero, con el precio, la comisión y el neto que fijó el servidor al publicar.
import './reventa.css'

import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { FuncionResumen, OfertaReventa } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { detalleOferta, ESTADO_OFERTA } from './logica'
import { RetirarOferta } from './Revender'

const OPERACIONES = ['GET /api/v1/yo/reventas', 'DELETE /api/v1/reventas/{oferta_id}'] as const

const conDatos = (f: OfertaReventa['funcion']): f is FuncionResumen => 'pelicula' in f

export function MisOfertas() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <Lista />
    </ExigeSesion>
  )
}

function Lista() {
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/yo/reventas', { senal }), [])
  const cabecera = (
    <>
      <p className="meta">
        <Link to="/entradas">‹ Mis entradas</Link>
      </p>
      <Titulo texto="Mis ofertas de reventa">Mis ofertas de reventa</Titulo>
    </>
  )
  if (carga.estado === 'cargando') {
    return (
      <>
        {cabecera}
        <Esqueleto filas={2} etiqueta="Cargando tus ofertas" />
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
  const ofertas = carga.datos.items
  return (
    <>
      {cabecera}
      {ofertas.length === 0 ? (
        <Vacio titulo="Aún no revendes ninguna entrada">
          <p>Si no puedes ir a una función, publica tu entrada desde Mis entradas.</p>
          <Link to="/entradas" className="boton">
            Ir a Mis entradas
          </Link>
        </Vacio>
      ) : (
        <ul className="lista-ofertas" aria-label="Tus ofertas">
          {ofertas.map((o) => {
            const f = o.funcion
            return (
              <li key={o.id} className="tarjeta-oferta">
                <div className="datos-oferta">
                  <h2>
                    {conDatos(f) ? f.pelicula.titulo : 'Entrada'} · Asiento {o.asiento_etiqueta}
                  </h2>
                  {conDatos(f) && (
                    <span className="meta">
                      {diaYHora(f.inicia_en)} · {f.sede.nombre} · Sala {f.sala.numero}
                    </span>
                  )}
                  <span className={`estado-oferta ${o.estado}`}>{ESTADO_OFERTA[o.estado]}</span>
                </div>
                <span className="precio-oferta">{soles(o.precio)}</span>
                <dl className="montos-reventa">
                  <div>
                    <dt>Comisión</dt>
                    <dd>{soles(o.comision)}</dd>
                  </div>
                  <div>
                    <dt>{o.estado === 'vendida' ? 'Te devolvemos' : 'Recibirías si se vende'}</dt>
                    <dd>{soles(o.neto)}</dd>
                  </div>
                </dl>
                <p className="meta">
                  {detalleOferta(o)}
                </p>
                {o.estado === 'publicada' && (
                  <div className="acciones-reventa">
                    <RetirarOferta
                      ofertaId={o.id}
                      entradaId={o.entrada_id}
                      etiqueta={o.asiento_etiqueta}
                      alRetirar={reintentar}
                    />
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}
