// Cancelar una compra (E12 §3 "Cancelar compra"; RN-27, RN-28) y las opciones por función
// cancelada (E12 §3 "Opciones por función cancelada"; RN-29), en el detalle de la compra. Toda
// elección irreversible pide confirmación dentro de la página con el monto que dio el servidor; el
// resultado es el que responde la API, nunca uno supuesto.
import '../reventa/reventa.css'

import { lazy, Suspense, useId, useState } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { Compra, OpcionCancelacion } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { mensajeDeError } from '../../../componentes/errores'
import { Esqueleto } from '../../../componentes/Estados'
import { diaYHora, soles } from '../../../componentes/formatos'
import { cancelable, reembolsoDeCancelacion } from '../reventa/logica'

// El cambio trae el mapa de asientos: se carga solo si la persona lo elige.
const CambioDeFuncion = lazy(async () => ({ default: (await import('./CambioDeFuncion')).CambioDeFuncion }))

/** "Cancelar compra" con su confirmación. Solo se ofrece si quedan entradas vigentes (E09 §7). */
export function CancelarCompra({ compra, alCancelar }: { compra: Compra; alCancelar: (c: Compra) => void }) {
  const [confirmando, setConfirmando] = useState(false)
  const accion = useAccion()
  const estado = cancelable(compra)
  if (estado.tipo === 'no') return null
  if (estado.tipo === 'en_reventa') {
    return (
      <p className="meta">
        Una de tus entradas está en reventa: para cancelar la compra, primero retírala desde{' '}
        <Link to="/reventas">Mis ofertas</Link>.
      </p>
    )
  }
  const vigentes = compra.entradas.filter((e) => e.estado === 'vigente')

  async function cancelar() {
    // El diálogo se cierra al confirmar: el resultado (y el monto devuelto) lo dice la respuesta.
    setConfirmando(false)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/compras/{compra_id}/cancelacion', { ruta: { compra_id: compra.id } }),
    )
    if (r.ok) alCancelar(r.valor)
  }

  return (
    <section className="seccion" aria-labelledby="titulo-cancelar">
      <h2 id="titulo-cancelar">¿No puedes ir?</h2>
      <p className="meta">
        Puedes cancelar la compra hasta 2 horas antes de la función y te devolvemos el dinero al mismo medio de pago.
        También puedes revender tus entradas desde <Link to="/entradas">Mis entradas</Link>.
      </p>
      {accion.error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(accion.error, { accion: 'cancelar' })}</p>
        </div>
      )}
      <button type="button" className="boton peligro" onClick={() => setConfirmando(true)} disabled={accion.ocupado}>
        Cancelar compra
      </button>
      <p role="status" className={accion.ocupado ? 'meta' : 'solo-lectores'}>
        {accion.ocupado ? 'Cancelando tu compra. No cierres esta pantalla.' : ''}
      </p>
      <Confirmar
        abierto={confirmando}
        titulo={`¿Cancelar la compra ${compra.codigo}?`}
        textoConfirmar="Sí, cancelar la compra"
        textoVolver="No, conservar mis entradas"
        peligro
        ocupado={accion.ocupado}
        alConfirmar={() => void cancelar()}
        alCerrar={() => setConfirmando(false)}
      >
        {estado.monto ? (
          <p>
            Anularemos tus entradas y te devolveremos <span className="precio">{soles(estado.monto)}</span> al mismo medio
            con el que pagaste.
          </p>
        ) : (
          <>
            <p>Anularemos estas entradas y te devolveremos su precio al mismo medio con el que pagaste:</p>
            <ul className="lista-simple">
              {vigentes.map((e) => (
                <li key={e.id}>
                  Asiento {e.asiento_etiqueta}: <span className="precio">{soles(e.precio)}</span>
                </li>
              ))}
            </ul>
          </>
        )}
        <p>Los asientos quedarán libres para otras personas. No se puede deshacer.</p>
      </Confirmar>
    </section>
  )
}

/** Lo que se ve tras cancelar: el reembolso que creó el servidor. */
export function AvisoCancelada({ compra }: { compra: Compra }) {
  const r = reembolsoDeCancelacion(compra)
  if (!r) return null
  const enTaquilla = r.estado === 'pendiente_en_taquilla'
  return (
    <div className="alerta info" role="status">
      <p>
        Cancelaste esta compra y anulamos sus entradas.{' '}
        {r.estado === 'completado'
          ? `Te devolvimos ${soles(r.monto)}.`
          : enTaquilla
            ? `Te devolveremos ${soles(r.monto)} en efectivo: acércate a la taquilla con el código ${compra.codigo}.`
            : `Te devolveremos ${soles(r.monto)} al mismo medio con el que pagaste; puede tardar unos días en verse.`}
      </p>
    </div>
  )
}

/** Opciones de una compra de una función cancelada: reembolso o cambio (RN-29). */
export function OpcionesFuncionCancelada({
  compra,
  opcion,
  alResolver,
}: {
  compra: Compra
  opcion: OpcionCancelacion
  alResolver: () => void
}) {
  const id = useId()
  const [confirmando, setConfirmando] = useState(false)
  const [cambiando, setCambiando] = useState(false)
  const accion = useAccion()
  const f = opcion.funcion
  const pelicula = f?.pelicula.titulo ?? ('pelicula' in compra.funcion ? compra.funcion.pelicula.titulo : 'la película')
  const cuando = f ? diaYHora(f.inicia_en) : null

  async function reembolso() {
    setConfirmando(false)
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/opciones-cancelacion/{opcion_id}/eleccion', {
        ruta: { opcion_id: opcion.id },
        cuerpo: { eleccion: 'reembolso' },
      }),
    )
    if (r.ok) alResolver()
  }

  if (opcion.estado !== 'pendiente') return <OpcionResuelta opcion={opcion} />
  return (
    <section className="opciones-cancelacion" aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`}>Cancelamos la función{cuando ? ` del ${cuando}` : ''}</h2>
      <p>
        Lo sentimos. Anulamos tus entradas y no tienes que pagar nada más. Elige antes del {diaYHora(opcion.vence_en)}:
        te devolvemos <span className="monto-tuyo">{soles(opcion.monto)}</span> o cambias tus entradas a otra función de{' '}
        {pelicula} sin costo. Si no eliges, te devolveremos el dinero automáticamente.
      </p>
      {opcion.funcion_sugerida && (
        <p className="meta">
          Te sugerimos la función del {diaYHora(opcion.funcion_sugerida.inicia_en)} en {opcion.funcion_sugerida.sede.nombre}
          , Sala {opcion.funcion_sugerida.sala.numero}.
        </p>
      )}
      {accion.error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(accion.error, { accion: 'elegir' })}</p>
        </div>
      )}
      {accion.ocupado && (
        <p role="status" className="meta">
          Registrando tu elección…
        </p>
      )}
      {!cambiando && (
        <div className="acciones-reventa">
          <button type="button" className="boton" onClick={() => setConfirmando(true)} disabled={accion.ocupado}>
            Quiero el reembolso de {soles(opcion.monto)}
          </button>
          <button type="button" className="boton secundario" onClick={() => setCambiando(true)} disabled={accion.ocupado}>
            Cambiar a otra función
          </button>
        </div>
      )}
      {cambiando && (
        <Suspense fallback={<Esqueleto filas={2} etiqueta="Cargando las funciones" />}>
          <CambioDeFuncion compra={compra} opcion={opcion} alVolver={() => setCambiando(false)} alCambiar={alResolver} />
        </Suspense>
      )}
      <Confirmar
        abierto={confirmando}
        titulo="¿Quieres el reembolso?"
        textoConfirmar="Sí, quiero el reembolso"
        textoVolver="No, volver"
        ocupado={accion.ocupado}
        alConfirmar={() => void reembolso()}
        alCerrar={() => setConfirmando(false)}
      >
        <p>
          Te devolveremos <span className="precio">{soles(opcion.monto)}</span> al mismo medio con el que pagaste. Después ya
          no podrás cambiar a otra función.
        </p>
      </Confirmar>
    </section>
  )
}

function OpcionResuelta({ opcion }: { opcion: OpcionCancelacion }) {
  const monto = soles(opcion.monto)
  const texto =
    opcion.estado === 'reembolso_elegido'
      ? `Elegiste el reembolso: te devolveremos ${monto} al mismo medio con el que pagaste. Puede tardar unos días en verse.`
      : opcion.estado === 'reembolso_automatico'
        ? `Pasó el plazo para elegir, así que te devolvemos ${monto} automáticamente al mismo medio con el que pagaste.`
        : 'Cambiaste tus entradas a otra función sin costo. Tus entradas nuevas, con su QR, están aquí abajo y en Mis entradas.'
  return (
    <div className={`alerta ${opcion.estado === 'cambio_elegido' ? 'exito' : 'info'}`} role="status">
      <p>La función original fue cancelada. {texto}</p>
    </div>
  )
}
