// Reventa desde la tarjeta de la entrada (E12 §3 "Reventa: publicar"; RF-CLI-15). Dos pasos dentro
// de la página: "Revender" abre el precio con la comisión estimada; "Publicar" la publica y muestra
// la comisión y el neto que respondió el servidor. Una entrada en reventa ofrece retirarla, con
// confirmación. Tras cada cambio, la copia del dispositivo se reemplaza por la del servidor: una
// entrada publicada no deja su QR guardado (RN-33).
import './reventa.css'

import { useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { Entrada, OfertaReventa } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { mensajeDeError } from '../../../componentes/errores'
import { soles } from '../../../componentes/formatos'
import { agregarEntradas } from '../../../sin_conexion/entradas'
import { COMISION_ESTIMADA_PCT, errorDePrecio, estimarMontos, normalizarPrecio, puedeRevender } from './logica'

/** Reemplaza la copia guardada de la entrada por la del servidor (sin QR si quedó en reventa). */
async function refrescarGuardada(entradaId: string, publicada?: Entrada): Promise<void> {
  try {
    const actual = await api.get('/api/v1/entradas/{entrada_id}', { ruta: { entrada_id: entradaId } })
    await agregarEntradas([actual])
  } catch {
    // Sin respuesta: al menos no queda un QR guardado de una entrada que ya se publicó.
    if (publicada) await agregarEntradas([{ ...publicada, token_qr: null }]).catch(() => undefined)
  }
}

export function AccionesReventa({ entrada, alCambiar }: { entrada: Entrada; alCambiar: () => void }) {
  // Vive aquí y no en <Publicar>: al recargar, la entrada ya está en reventa y <Publicar> se desmonta.
  const [publicada, setPublicada] = useState<OfertaReventa | null>(null)
  const enReventa = entrada.estado === 'en_reventa' && entrada.oferta_reventa_id
  return (
    <>
      {publicada && publicada.entrada_id === entrada.id && <Publicada oferta={publicada} />}
      {enReventa ? (
        <RetirarOferta
          entradaId={entrada.id}
          etiqueta={entrada.asiento_etiqueta}
          ofertaId={entrada.oferta_reventa_id ?? ''}
          alRetirar={() => {
            setPublicada(null)
            alCambiar()
          }}
        />
      ) : (
        puedeRevender(entrada) && (
          <Publicar
            entrada={entrada}
            alPublicar={(o) => {
              setPublicada(o)
              alCambiar()
            }}
          />
        )
      )}
    </>
  )
}

function Publicar({ entrada, alPublicar }: { entrada: Entrada; alPublicar: (o: OfertaReventa) => void }) {
  const id = useId()
  const [abierto, setAbierto] = useState(false)
  const [precio, setPrecio] = useState('')
  const [tocado, setTocado] = useState(false)
  const accion = useAccion()

  const error = errorDePrecio(precio, entrada.precio)
  const valido = error === null ? normalizarPrecio(precio) : null
  const estimado = valido ? estimarMontos(valido) : null

  async function publicar(e: FormEvent) {
    e.preventDefault()
    setTocado(true)
    if (!valido) return
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/reventas', { cuerpo: { entrada_id: entrada.id, precio: valido } }),
    )
    if (!r.ok) return
    await refrescarGuardada(entrada.id, entrada)
    alPublicar(r.valor)
  }

  if (!abierto) {
    return (
      <div className="acciones-reventa">
        <button type="button" className="boton secundario" aria-expanded={false} onClick={() => setAbierto(true)}>
          Revender esta entrada
        </button>
      </div>
    )
  }
  const muestraError = tocado && error
  return (
    <form className="formulario-reventa" onSubmit={publicar} noValidate aria-labelledby={`${id}-titulo`}>
      <h4 id={`${id}-titulo`}>Revender el asiento {entrada.asiento_etiqueta}</h4>
      <div className="campo">
        <label htmlFor={`${id}-precio`}>Precio de reventa (S/)</label>
        <input
          id={`${id}-precio`}
          inputMode="decimal"
          autoComplete="off"
          placeholder={entrada.precio}
          value={precio}
          aria-invalid={muestraError ? true : undefined}
          aria-describedby={`${id}-ayuda${muestraError ? ` ${id}-error` : ''}`}
          onChange={(ev) => setPrecio(ev.target.value)}
          onBlur={() => setTocado(true)}
        />
        <span id={`${id}-ayuda`} className="ayuda">
          Hasta {soles(entrada.precio)} (lo que pagaste), en múltiplos de S/ 0.50.
        </span>
        {muestraError && (
          <span id={`${id}-error`} className="error-campo">
            {error}
          </span>
        )}
      </div>
      {estimado && valido && (
        <dl className="montos-reventa" aria-live="polite">
          <div>
            <dt>Comisión estimada ({COMISION_ESTIMADA_PCT} %)</dt>
            <dd className="precio">{soles(estimado.comision)}</dd>
          </div>
          <div>
            <dt>Recibirías si se vende</dt>
            <dd className="precio">{soles(estimado.neto)}</dd>
          </div>
        </dl>
      )}
      <p className="meta">
        Mientras esté a la venta, tu entrada no mostrará su QR. Confirmamos la comisión al publicar; puedes retirarla
        mientras nadie la esté pagando.
      </p>
      {accion.error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(accion.error, { accion: 'publicar', precioPagado: entrada.precio })}</p>
        </div>
      )}
      <div className="acciones-reventa">
        <button type="button" className="boton secundario" onClick={() => setAbierto(false)} disabled={accion.ocupado}>
          No revender
        </button>
        <button type="submit" className="boton" disabled={accion.ocupado}>
          {accion.ocupado ? 'Publicando…' : valido ? `Publicar a ${soles(valido)}` : 'Publicar'}
        </button>
      </div>
    </form>
  )
}

function Publicada({ oferta }: { oferta: OfertaReventa }) {
  return (
    <div className="alerta exito" role="status">
      <p>
        Publicada en reventa a {soles(oferta.precio)}. Comisión: {soles(oferta.comision)}. Si se vende, te devolveremos{' '}
        {soles(oferta.neto)} al medio con el que pagaste. <Link to="/reventas">Ver mis ofertas</Link>
      </p>
    </div>
  )
}

/** "Retirar de la reventa" con confirmación (RN-33). Lo usan la tarjeta de la entrada y Mis ofertas. */
export function RetirarOferta({
  ofertaId,
  entradaId,
  etiqueta,
  alRetirar,
}: {
  ofertaId: string
  entradaId: string
  etiqueta: string
  alRetirar: () => void
}) {
  const [confirmando, setConfirmando] = useState(false)
  const [retirada, setRetirada] = useState(false)
  const accion = useAccion()

  async function retirar() {
    const r = await accion.ejecutar(() => api.delete('/api/v1/reventas/{oferta_id}', { ruta: { oferta_id: ofertaId } }))
    setConfirmando(false)
    if (!r.ok) return
    setRetirada(true)
    await refrescarGuardada(entradaId)
    alRetirar()
  }

  return (
    <div className="acciones-reventa">
      {retirada ? (
        <p className="alerta exito" role="status">
          Retiraste la oferta. Tu entrada vuelve a mostrar su QR.
        </p>
      ) : (
        <button type="button" className="boton secundario" onClick={() => setConfirmando(true)} disabled={accion.ocupado}>
          Retirar de la reventa
        </button>
      )}
      {accion.error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(accion.error, { accion: 'retirar' })}</p>
        </div>
      )}
      <Confirmar
        abierto={confirmando}
        titulo={`¿Retirar el asiento ${etiqueta} de la reventa?`}
        textoConfirmar="Sí, retirar la oferta"
        textoVolver="No, dejarla publicada"
        ocupado={accion.ocupado}
        alConfirmar={() => void retirar()}
        alCerrar={() => setConfirmando(false)}
      >
        <p>Dejará de estar a la venta y tu entrada volverá a mostrar su QR. No hay ningún cobro.</p>
      </Confirmar>
    </div>
  )
}
