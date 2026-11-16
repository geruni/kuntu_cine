// Buscar una compra por su código (E12 §3; E07 §6 `GET /taquilla/compras?codigo=`; RF-TAQ-03):
// volver a mostrar o imprimir sus QR, pagar en efectivo un reembolso `pendiente_en_taquilla`
// (RN-27) y regularizar la tarifa de una entrada reducida (RN-17, E09 §17.3).
import { useEffect, useRef, useState, type FormEvent } from 'react'

import { api, ErrorApi } from '../../api/cliente'
import type { Compra } from '../../api/tipos'
import { mensajeDeError } from '../../componentes/errores'
import { soles } from '../../componentes/formatos'
import { ESTADO_EN_PALABRAS, nombreTipo, vistaCompra } from '../cliente/compra/logica'
import { Cobro } from './Cobro'
import { EntradasImprimibles } from './Imprimible'
import { esCompra, normalizarCodigoCompra, regularizables, reembolsosPorPagar, teclaDe } from './logica'

type Resultado = { estado: 'nada' } | { estado: 'buscando' } | { estado: 'listo'; compra: Compra } | { estado: 'error'; texto: string }

function mensajeBusqueda(e: unknown): string {
  if (e instanceof ErrorApi && e.codigo === 'NO_ENCONTRADO') {
    return 'No hay ninguna compra de esta sede con ese código. Revisa las letras y números del comprobante o del correo.'
  }
  return mensajeDeError(e)
}

function mensajeRegularizacion(e: unknown): string {
  if (e instanceof ErrorApi) {
    if (e.codigo === 'ESTADO_INVALIDO') return 'Esta entrada no se puede regularizar (ya se usó, es una cortesía o ya es de adulto). No se cobró nada.'
    if (e.codigo === 'VENTA_CERRADA') return 'Ya pasó el cierre del ingreso de esta función: no se puede regularizar. No se cobró nada.'
    if (e.codigo === 'TURNO_CAJA_REQUERIDO') return 'No tienes un turno de caja abierto. No se cobró nada. Abre un turno para regularizar.'
  }
  return mensajeDeError(e)
}

export function Buscar() {
  const [texto, setTexto] = useState('')
  const [errorCampo, setErrorCampo] = useState<string | null>(null)
  const [resultado, setResultado] = useState<Resultado>({ estado: 'nada' })
  const [aviso, setAviso] = useState<{ clase: 'error' | 'info'; texto: string } | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [regularizacion, setRegularizacion] = useState<Compra | null>(null)
  const cuadro = useRef<HTMLInputElement>(null)
  useEffect(() => cuadro.current?.focus(), [])

  async function cargar(codigo: string) {
    setResultado({ estado: 'buscando' })
    try {
      setResultado({ estado: 'listo', compra: await api.get('/api/v1/taquilla/compras', { consulta: { codigo } }) })
    } catch (e) {
      setResultado({ estado: 'error', texto: mensajeBusqueda(e) })
    }
  }

  async function buscar(e: FormEvent) {
    e.preventDefault()
    const codigo = normalizarCodigoCompra(texto)
    if (!codigo) {
      setErrorCampo('El código tiene la forma KC- y 8 letras o números, por ejemplo KC-7H2K9QXM.')
      return
    }
    setErrorCampo(null)
    setAviso(null)
    setRegularizacion(null)
    await cargar(codigo)
  }

  async function pagarReembolso(compra: Compra, reembolsoId: string) {
    if (ocupado) return
    setOcupado(true)
    setAviso(null)
    try {
      const r = await api.post('/api/v1/taquilla/reembolsos/{reembolso_id}/pago-en-efectivo', { ruta: { reembolso_id: reembolsoId } })
      setAviso({ clase: 'info', texto: `Entrega ${soles(r.monto)} en efectivo al cliente. El reembolso quedó pagado y se registró la salida de caja.` })
      await cargar(compra.codigo)
    } catch (e) {
      setAviso({
        clase: 'error',
        texto:
          e instanceof ErrorApi && e.codigo === 'ESTADO_INVALIDO'
            ? 'Este reembolso ya se pagó o no es en efectivo. No salió dinero de la caja.'
            : mensajeDeError(e),
      })
    } finally {
      setOcupado(false)
    }
  }

  async function regularizar(compra: Compra, entradaId: string) {
    if (ocupado) return
    setOcupado(true)
    setAviso(null)
    try {
      const r = await api.post('/api/v1/taquilla/entradas/{entrada_id}/regularizacion', { ruta: { entrada_id: entradaId } })
      if (esCompra(r)) setRegularizacion(r)
      else {
        setAviso({ clase: 'info', texto: `La entrada ${r.asiento_etiqueta} quedó con tarifa de adulto, sin diferencia que cobrar.` })
        await cargar(compra.codigo)
      }
    } catch (e) {
      setAviso({ clase: 'error', texto: mensajeRegularizacion(e) })
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="panel-taquilla" aria-labelledby="titulo-buscar">
      <h2 id="titulo-buscar">Buscar compra por código</h2>
      <form className="busqueda" onSubmit={(e) => void buscar(e)} noValidate role="search">
        <div className="campo">
          <label htmlFor="taq-codigo">Código de compra</label>
          <input
            ref={cuadro}
            id="taq-codigo"
            autoComplete="off"
            autoCapitalize="characters"
            placeholder="KC-XXXXXXXX"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            aria-invalid={errorCampo ? true : undefined}
            aria-describedby={errorCampo ? 'taq-codigo-error' : undefined}
            aria-keyshortcuts={teclaDe('buscar')}
          />
          {errorCampo && (
            <p className="error-campo" id="taq-codigo-error">
              {errorCampo}
            </p>
          )}
        </div>
        <button type="submit" className="boton">
          Buscar
        </button>
      </form>
      {resultado.estado === 'buscando' && (
        <p role="status" className="meta">
          Buscando…
        </p>
      )}
      {resultado.estado === 'error' && (
        <p className="alerta error" role="alert">
          {resultado.texto}
        </p>
      )}
      {aviso && (
        <p className={`alerta ${aviso.clase}`} role={aviso.clase === 'error' ? 'alert' : 'status'}>
          {aviso.texto}
        </p>
      )}
      {resultado.estado === 'listo' && (
        <DetalleCompra
          compra={resultado.compra}
          ocupado={ocupado}
          pagarReembolso={(id) => void pagarReembolso(resultado.compra, id)}
          regularizar={(id) => void regularizar(resultado.compra, id)}
        />
      )}
      {regularizacion && resultado.estado === 'listo' && (
        <div className="seccion">
          <p>
            Diferencia hasta la tarifa de adulto: <strong className="precio">{soles(regularizacion.total)}</strong>.
          </p>
          <Cobro
            compra={regularizacion}
            preparar={async () => regularizacion}
            alCompletar={() => {
              setRegularizacion(null)
              setAviso({ clase: 'info', texto: 'Diferencia cobrada. La entrada quedó con tarifa de adulto y ya no pide documento.' })
              void cargar(resultado.compra.codigo)
            }}
            alTerminar={(m) => {
              setRegularizacion(null)
              setAviso({ clase: 'error', texto: m })
            }}
          />
        </div>
      )}
    </section>
  )
}

function DetalleCompra({
  compra,
  ocupado,
  pagarReembolso,
  regularizar,
}: {
  compra: Compra
  ocupado: boolean
  pagarReembolso: (id: string) => void
  regularizar: (id: string) => void
}) {
  const porPagar = reembolsosPorPagar(compra)
  const reducidas = regularizables(compra)
  return (
    <div className="seccion">
      <dl className="montos">
        <dt>Estado</dt>
        <dd>{ESTADO_EN_PALABRAS[vistaCompra(compra)]}</dd>
        <dt>Canal</dt>
        <dd>{compra.canal === 'taquilla' ? 'Taquilla' : 'Web'}</dd>
        <dt>Total</dt>
        <dd className="precio">{soles(compra.total)}</dd>
      </dl>
      {compra.entradas.length > 0 ? (
        <EntradasImprimibles compra={compra} titulo="Compra" />
      ) : (
        <p className="meta">Esta compra no tiene entradas emitidas.</p>
      )}
      {porPagar.length > 0 && (
        <div className="seccion">
          <h3>Reembolsos por pagar en efectivo</h3>
          <ul className="lista-taquilla">
            {porPagar.map((r) => (
              <li key={r.id}>
                <span className="precio">{soles(r.monto)}</span>
                <button type="button" className="boton" disabled={ocupado} onClick={() => pagarReembolso(r.id)}>
                  Pagar {soles(r.monto)} en efectivo
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {reducidas.length > 0 && (
        <div className="seccion">
          <h3>Regularizar tarifa</h3>
          <p className="meta">Si el cliente no presenta el documento de su tarifa, cobra la diferencia hasta la de adulto.</p>
          <ul className="lista-taquilla">
            {reducidas.map((e) => (
              <li key={e.id}>
                <span>
                  Asiento {e.asiento_etiqueta} · {nombreTipo(e.tipo_entrada)}
                </span>
                <button type="button" className="boton secundario" disabled={ocupado} onClick={() => regularizar(e.id)}>
                  Regularizar {e.asiento_etiqueta} a adulto
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
