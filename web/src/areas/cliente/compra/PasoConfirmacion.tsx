// Paso 5 del flujo de compra (E12 §2) y detalle de una compra del historial. Con el pago en
// proceso muestra "Estamos confirmando tu pago" y escucha `compra:<id>` (E08 §3.3); la instantánea
// es `GET /compras/{id}`. Nunca muestra el botón de pagar ni da por rechazado un pago sin respuesta.
import './compra.css'

import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router'

import { api, ErrorApi } from '../../../api/cliente'
import { CanalesEnVivo } from '../../../api/sse'
import type { Compra } from '../../../api/tipos'
import { mensajeDeError, MENSAJE_PAGO_EN_PROCESO } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { agregarEntradas } from '../../../sin_conexion/entradas'
import { TarjetaEntrada } from '../entradas/TarjetaEntrada'
import { esFinal, leerEnCurso, nombreTipo, vistaCompra, type VistaCompra } from './logica'

const OPERACIONES = ['GET /api/v1/compras/{compra_id}'] as const

/** Red de seguridad mientras se confirma: el canal en vivo es de mejor esfuerzo (E08 §3). */
const SONDEO_MS = 5_000

export function PasoConfirmacion() {
  const { id = '' } = useParams()
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <Confirmacion key={id} compraId={id} />
    </ExigeSesion>
  )
}

function Confirmacion({ compraId }: { compraId: string }) {
  const inicial = (useLocation().state as { compra?: Compra } | null)?.compra
  const [compra, setCompra] = useState<Compra | null>(inicial?.id === compraId ? inicial : null)
  const [falla, setFalla] = useState<unknown>(null)
  const [vuelta, setVuelta] = useState(0)
  const vista = compra ? vistaCompra(compra) : null
  const confirmando = vista === null || vista === 'confirmando'

  useEffect(() => {
    if (!confirmando && compra) return
    let vigente = true
    const control = new AbortController()
    const pedir = async () => {
      const c = await api.get('/api/v1/compras/{compra_id}', { ruta: { compra_id: compraId }, senal: control.signal })
      if (vigente) {
        setCompra(c)
        setFalla(null)
      }
    }
    // Primero la instantánea; si sigue en proceso, el canal y el sondeo la adelantan.
    const vivo = new CanalesEnVivo({
      canales: [`compra:${compraId}`],
      instantanea: pedir,
      alMensaje: (m) => {
        if (m.tipo === 'compra.actualizada') void pedir().catch(() => undefined)
      },
    })
    pedir().then(
      () => {
        if (vigente) vivo.abrir()
      },
      (e: unknown) => {
        if (vigente && !(e instanceof DOMException && e.name === 'AbortError')) setFalla(e)
      },
    )
    const sondeo = setInterval(() => void pedir().catch(() => undefined), SONDEO_MS)
    return () => {
      vigente = false
      control.abort()
      clearInterval(sondeo)
      vivo.cerrar()
    }
    // Se vuelve a escuchar solo si cambia si está en proceso o se pide reintentar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [compraId, confirmando, vuelta])

  useEffect(() => {
    if (!compra || !vista || !esFinal(vista)) return
    // E12 §7: las entradas se guardan en el dispositivo al recibirlas.
    void agregarEntradas(compra.entradas).catch(() => undefined)
    // La compra en curso terminó: el paso 3 ya no debe ofrecerla.
    const enCurso = leerEnCurso(sessionStorage)
    if (enCurso?.compraId === compra.id) {
      try {
        sessionStorage.removeItem('kc-compra')
        sessionStorage.removeItem('kc-compra-eleccion')
      } catch {
        // Nada que borrar.
      }
    }
  }, [compra, vista])

  if (falla && !compra) {
    return (
      <>
        <Titulo texto="Compra">Tu compra</Titulo>
        <ErrorConReintento
          error={falla}
          reintentar={() => {
            setFalla(null)
            setVuelta((v) => v + 1)
          }}
        />
      </>
    )
  }
  if (!compra || !vista) return <Esqueleto filas={3} etiqueta="Cargando tu compra" />
  return <Detalle compra={compra} vista={vista} />
}

const TITULOS: Record<VistaCompra, string> = {
  por_pagar: 'Tu compra está pendiente de pago',
  confirmando: 'Estamos confirmando tu pago',
  completada: 'Compra completada: tus entradas',
  reembolsando: 'No pudimos emitir tus entradas',
  reembolsada: 'Te devolvimos tu dinero',
  fallida: 'La compra no se completó',
  expirada: 'Tu apartado venció',
}

function Detalle({ compra, vista }: { compra: Compra; vista: VistaCompra }) {
  const f = 'pelicula' in compra.funcion ? compra.funcion : null
  const funcionId = compra.funcion.id
  const total = soles(compra.total)
  return (
    <>
      <p className="meta">
        {vista === 'completada' ? 'Paso 5 de 5 · ' : ''}Compra {compra.codigo}
      </p>
      <Titulo texto={TITULOS[vista]}>{TITULOS[vista]}</Titulo>
      {f && (
        <p className="meta">
          {f.pelicula.titulo} · {diaYHora(f.inicia_en)} · {f.sede.nombre} · Sala {f.sala.numero}
        </p>
      )}

      {vista === 'confirmando' && (
        <div className="alerta info confirmando" role="status" aria-live="polite">
          <span className="girando" aria-hidden="true" />
          <p>{MENSAJE_PAGO_EN_PROCESO}</p>
        </div>
      )}
      {vista === 'completada' && (
        <div className="alerta exito" role="status">
          <p>
            Pagaste {total}. Te enviamos el detalle y tu comprobante al correo. Tus entradas también quedan en{' '}
            <Link to="/entradas">Mis entradas</Link>, incluso sin conexión.
          </p>
        </div>
      )}
      {vista === 'reembolsando' && (
        <div className="alerta error" role="status">
          <p>No pudimos emitir tus entradas. Te devolveremos {total} automáticamente.</p>
        </div>
      )}
      {vista === 'reembolsada' && (
        <div className="alerta info" role="status">
          <p>Devolvimos {total} al mismo medio con el que pagaste. Puede tardar unos días en verse en tu cuenta.</p>
        </div>
      )}
      {vista === 'fallida' && (
        <div className="alerta error" role="status">
          <p>{mensajeDeError(new ErrorApi(402, 'PAGO_RECHAZADO', null, {}), { reintentable: false })}</p>
        </div>
      )}
      {vista === 'expirada' && (
        <div className="alerta error" role="status">
          <p>{mensajeDeError(new ErrorApi(410, 'APARTADO_VENCIDO', null, {}))}</p>
        </div>
      )}

      {vista === 'por_pagar' && (
        <Link to={`/compra/${compra.id}/pago`} className="boton ancho">
          Ir al pago
        </Link>
      )}
      {(vista === 'fallida' || vista === 'expirada') && (
        <Link to={`/funcion/${funcionId}/asientos`} className="boton ancho">
          Volver a elegir asientos
        </Link>
      )}

      {compra.entradas.length > 0 && (
        <section className="seccion" aria-labelledby="titulo-entradas">
          <h2 id="titulo-entradas">Tus entradas</h2>
          {compra.entradas.map((e) => (
            <TarjetaEntrada key={e.id} entrada={e} />
          ))}
        </section>
      )}

      <section className="seccion resumen-compra" aria-labelledby="titulo-resumen">
        <h2 id="titulo-resumen">Resumen</h2>
        <table>
          <caption className="solo-lectores">Entradas de la compra {compra.codigo}</caption>
          <thead>
            <tr>
              <th scope="col">Asiento</th>
              <th scope="col">Tipo</th>
              <th scope="col">Precio</th>
            </tr>
          </thead>
          <tbody>
            {compra.items.map((i) => (
              <tr key={i.asiento_id}>
                <td>{i.etiqueta}</td>
                <td>{nombreTipo(i.tipo_entrada)}</td>
                <td className="precio">{soles(i.precio)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" colSpan={2}>
                Total
              </th>
              <td className="precio">{total}</td>
            </tr>
          </tfoot>
        </table>
        {compra.comprobantes.length > 0 && (
          <ul className="meta lista-simple">
            {compra.comprobantes.map((c) => (
              <li key={c.id}>
                {c.tipo === 'factura' ? 'Factura' : c.tipo === 'boleta' ? 'Boleta' : 'Nota de crédito'}
                {c.serie && c.numero !== null ? ` ${c.serie}-${c.numero}` : ''} · {c.estado === 'emitido' ? 'emitido' : 'en emisión'}
              </li>
            ))}
          </ul>
        )}
        {compra.reembolsos.length > 0 && (
          <ul className="meta lista-simple">
            {compra.reembolsos.map((r) => (
              <li key={r.id}>
                Devolución de {soles(r.monto)} · {r.estado === 'completado' ? 'completada' : 'en curso'}
              </li>
            ))}
          </ul>
        )}
      </section>

      <p>
        <Link to="/entradas">Mis entradas</Link> · <Link to="/compras">Historial de compras</Link>
      </p>
    </>
  )
}
