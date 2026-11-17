// Ofertas de reventa de una función (E12 §3 "Reventa: ofertas de una función"; RF-CLI-15, RN-34).
// "Comprar" reserva la oferta (`POST /reventas/{id}/compras`, con el comprobante) y lleva al mismo
// paso de pago que cualquier compra (`/compra/:id/pago`): clave de idempotencia, tokenización y el
// `202` "Estamos confirmando tu pago" son los de T-028. El precio lo pone el servidor.
import '../compra/compra.css'
import './reventa.css'

import { useId, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { api, ErrorApi } from '../../../api/cliente'
import type { OfertaReventa } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { COMPROBANTE_INICIAL, erroresComprobante, type FormularioComprobante } from '../compra/logica'

const OPERACIONES = [
  'GET /api/v1/funciones/{funcion_id}/reventas',
  'GET /api/v1/yo/reventas',
  'POST /api/v1/reventas/{oferta_id}/compras',
] as const

export function OfertasFuncion() {
  const { id = '' } = useParams()
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <Ofertas key={id} funcionId={id} />
    </ExigeSesion>
  )
}

function Ofertas({ funcionId }: { funcionId: string }) {
  const navegar = useNavigate()
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [funcion, ofertas, mias] = await Promise.all([
        api.get('/api/v1/funciones/{funcion_id}', { ruta: { funcion_id: funcionId }, senal }),
        api.get('/api/v1/funciones/{funcion_id}/reventas', { ruta: { funcion_id: funcionId }, senal }),
        api.get('/api/v1/yo/reventas', { senal }),
      ])
      return { funcion, ofertas: ofertas.items, mias: new Set(mias.items.map((o) => o.id)) }
    },
    [funcionId],
  )
  const [comprobante, setComprobante] = useState<FormularioComprobante>(COMPROBANTE_INICIAL)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [comprando, setComprando] = useState<string | null>(null)
  const accion = useAccion()

  const mapa = `/funcion/${funcionId}/asientos`
  const cabecera = (titulo?: string, fecha?: string) => (
    <>
      <p className="meta">
        <Link to={mapa}>‹ Mapa de asientos</Link>
      </p>
      <Titulo texto="Entradas en reventa">Entradas en reventa</Titulo>
      {titulo && <p className="meta">{titulo}{fecha ? ` · ${fecha}` : ''}</p>}
    </>
  )
  if (carga.estado === 'cargando') {
    return (
      <>
        {cabecera()}
        <Esqueleto filas={3} etiqueta="Cargando las ofertas" />
      </>
    )
  }
  if (carga.estado === 'error') {
    return (
      <>
        {cabecera()}
        <ErrorConReintento error={carga.error} reintentar={reintentar} />
      </>
    )
  }
  const { funcion, ofertas, mias } = carga.datos
  const fecha = `${diaYHora(funcion.inicia_en)} · ${funcion.sede.nombre} · Sala ${funcion.sala.numero}`

  async function comprar(o: OfertaReventa) {
    const errs = erroresComprobante(comprobante, false)
    setErrores(errs)
    if (Object.keys(errs).length > 0) return
    setComprando(o.id)
    const cuerpo = {
      comprobante:
        comprobante.tipo === 'factura'
          ? { tipo: 'factura', ruc: comprobante.ruc.trim(), razon_social: comprobante.razonSocial.trim() }
          : { tipo: 'boleta', dni: comprobante.dni.trim() || null },
    }
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/reventas/{oferta_id}/compras', { ruta: { oferta_id: o.id }, cuerpo }),
    )
    if (r.ok) {
      await navegar(`/compra/${r.valor.id}/pago`)
      return
    }
    setErrores(erroresDeCampo(r.error))
    // La oferta ya no está: se vuelve a pedir la lista.
    if (r.error instanceof ErrorApi && r.error.codigo === 'OFERTA_NO_DISPONIBLE') reintentar()
  }

  const sinPase = accion.error instanceof ErrorApi && accion.error.codigo === 'PASE_REQUERIDO'
  return (
    <>
      {cabecera(funcion.pelicula.titulo, fecha)}
      <p>
        Entradas que otras personas compraron y ahora revenden, a su precio o menos. Al comprar una, la entrada pasa a
        tu nombre con un QR nuevo.
      </p>
      {accion.error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(accion.error, { accion: 'comprar_oferta' })}</p>
          {sinPase && (
            <Link to={mapa} className="boton secundario">
              Volver a la fila
            </Link>
          )}
        </div>
      )}
      {ofertas.length === 0 ? (
        <Vacio titulo="Nadie revende entradas para esta función por ahora">
          <p>Puedes elegir asientos disponibles en el mapa o volver más tarde.</p>
          <Link to={mapa} className="boton">
            Elegir asientos
          </Link>
        </Vacio>
      ) : (
        <>
          <Comprobante valor={comprobante} errores={errores} alCambiar={setComprobante} />
          <ul className="lista-ofertas rejilla" aria-label="Ofertas de reventa">
            {ofertas.map((o) => {
              const propia = mias.has(o.id)
              return (
                <li key={o.id} className="tarjeta-oferta">
                  <div className="datos-oferta">
                    <h2>Asiento {o.asiento_etiqueta}</h2>
                    <span className="meta">Tarifa adulto · publicada el {diaYHora(o.publicada_en)}</span>
                  </div>
                  <span className="precio-oferta">{soles(o.precio)}</span>
                  <div className="acciones-reventa">
                    {propia ? (
                      <p className="meta">Es tu oferta. La puedes retirar desde Mis ofertas.</p>
                    ) : (
                      <button
                        type="button"
                        className="boton"
                        disabled={accion.ocupado}
                        onClick={() => void comprar(o)}
                      >
                        {accion.ocupado && comprando === o.id
                          ? 'Reservando…'
                          : `Comprar el asiento ${o.asiento_etiqueta} a ${soles(o.precio)}`}
                      </button>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="meta">
            Al pulsar “Comprar”, la entrada queda reservada para ti mientras pagas. Si no pagas a tiempo, vuelve a la
            venta y no se te cobra nada.
          </p>
        </>
      )}
    </>
  )
}

/** Boleta por defecto; "Necesito factura" pide RUC y razón social (E12 §2 paso 3). */
function Comprobante({
  valor,
  errores,
  alCambiar,
}: {
  valor: FormularioComprobante
  errores: Record<string, string>
  alCambiar: (f: FormularioComprobante) => void
}) {
  const id = useId()
  const factura = valor.tipo === 'factura'
  const campo = (clave: 'ruc' | 'razonSocial', etiqueta: string, extra: { inputMode?: 'numeric'; maxLength?: number }) => {
    const nombre = clave === 'razonSocial' ? 'razon_social' : 'ruc'
    const error = errores[nombre] ?? errores[`comprobante.${nombre}`]
    return (
      <div className="campo">
        <label htmlFor={`${id}-${clave}`}>{etiqueta}</label>
        <input
          id={`${id}-${clave}`}
          value={valor[clave]}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-${clave}-error` : undefined}
          onChange={(e) => alCambiar({ ...valor, [clave]: e.target.value })}
          {...extra}
        />
        {error && (
          <span id={`${id}-${clave}-error`} className="error-campo">
            {error}
          </span>
        )}
      </div>
    )
  }
  return (
    <div className="seccion">
      <label className="casilla">
        <input
          type="checkbox"
          checked={factura}
          onChange={(e) => alCambiar({ ...valor, tipo: e.target.checked ? 'factura' : 'boleta' })}
        />
        <span>Necesito factura (si no, te damos boleta)</span>
      </label>
      {factura && (
        <div className="dos-columnas">
          {campo('ruc', 'RUC', { inputMode: 'numeric', maxLength: 11 })}
          {campo('razonSocial', 'Razón social', { maxLength: 200 })}
        </div>
      )}
    </div>
  )
}
