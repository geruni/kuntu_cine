// Turno de caja (E12 §3 "Abrir turno" y "Cierre con arqueo"; E07 §11; E09 §17.2; RN-46). Los
// montos del arqueo (esperado, diferencia) vienen de la API; la pantalla solo compara el contado
// con el esperado, al céntimo, para pedir el motivo antes de enviar.
import { useEffect, useState, type FormEvent } from 'react'

import { api, ErrorApi } from '../../api/cliente'
import type { Turno } from '../../api/tipos'
import { ErrorConReintento, Esqueleto } from '../../componentes/Estados'
import { diaYHora, hora, soles } from '../../componentes/formatos'
import { Titulo } from '../../componentes/Titulo'
import { mensajeApertura, mensajeCierre, montosIguales, normalizarMonto } from './logica'

export function AbrirTurno({ alAbrir }: { alAbrir: (t: Turno) => void }) {
  const [fondo, setFondo] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [errorCampo, setErrorCampo] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function abrir(e: FormEvent) {
    e.preventDefault()
    if (ocupado) return
    const monto = normalizarMonto(fondo)
    if (!monto) {
      setErrorCampo('Escribe el fondo inicial de la caja, por ejemplo 200.00 (puede ser 0.00).')
      setError('Revisa el fondo inicial. No se abrió el turno.')
      return
    }
    setErrorCampo(null)
    setError(null)
    setOcupado(true)
    try {
      alAbrir(await api.post('/api/v1/taquilla/turnos', { cuerpo: { fondo_inicial: monto } }))
    } catch (err) {
      setError(mensajeApertura(err))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <div className="seccion">
      <Titulo texto="Taquilla: abrir turno">Abrir turno de caja</Titulo>
      <p>Para vender en taquilla necesitas un turno abierto. Cuenta el efectivo con el que empiezas.</p>
      <form className="formulario" onSubmit={abrir} noValidate>
        {error && (
          <p className="alerta error" role="alert">
            {error}
          </p>
        )}
        <div className="campo">
          <label htmlFor="taq-fondo">Fondo inicial</label>
          <input
            id="taq-fondo"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={fondo}
            onChange={(e) => setFondo(e.target.value)}
            aria-invalid={errorCampo ? true : undefined}
            aria-describedby={errorCampo ? 'taq-fondo-error' : undefined}
          />
          {errorCampo && (
            <p className="error-campo" id="taq-fondo-error">
              {errorCampo}
            </p>
          )}
        </div>
        <button type="submit" className="boton ancho" disabled={ocupado}>
          {ocupado ? 'Abriendo…' : 'Abrir turno'}
        </button>
      </form>
    </div>
  )
}

/** Resumen del arqueo con los montos de la API. */
function Arqueo({ turno }: { turno: Turno }) {
  return (
    <dl className="montos">
      <dt>Abierto</dt>
      <dd>{diaYHora(turno.abierto_en)}</dd>
      <dt>Fondo inicial</dt>
      <dd className="precio">{soles(turno.fondo_inicial)}</dd>
      <dt>Ventas en efectivo</dt>
      <dd className="precio">{soles(turno.ventas.efectivo)}</dd>
      <dt>Ventas con Yape</dt>
      <dd className="precio">{soles(turno.ventas.yape)}</dd>
      <dt>Ventas con tarjeta</dt>
      <dd className="precio">{soles(turno.ventas.tarjeta)}</dd>
      <dt>Reembolsos en efectivo</dt>
      <dd className="precio">{soles(turno.reembolsos_efectivo)}</dd>
      <dt>Efectivo esperado</dt>
      <dd className="precio">
        <strong>{soles(turno.efectivo_esperado)}</strong>
      </dd>
    </dl>
  )
}

export function PanelCierre({ alCerrar, alCancelar }: { alCerrar: (t: Turno) => void; alCancelar: () => void }) {
  const [turno, setTurno] = useState<Turno | null>(null)
  const [falla, setFalla] = useState<unknown>(null)
  const [vuelta, setVuelta] = useState(0)
  const [contado, setContado] = useState('')
  const [motivo, setMotivo] = useState('')
  const [forzarMotivo, setForzarMotivo] = useState(false)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  // El esperado se pide al abrir el panel: el del encabezado puede ser de antes de la última venta.
  useEffect(() => {
    const control = new AbortController()
    api.get('/api/v1/taquilla/turnos/actual', { senal: control.signal }).then(
      (t) => {
        setTurno(t)
        setFalla(null)
      },
      (e: unknown) => {
        if (!control.signal.aborted) setFalla(e)
      },
    )
    return () => control.abort()
  }, [vuelta])

  const normalizado = normalizarMonto(contado)
  const hayDiferencia = turno !== null && typeof normalizado === 'string' && !montosIguales(normalizado, turno.efectivo_esperado)
  const pideMotivo = hayDiferencia || forzarMotivo

  async function cerrar(e: FormEvent) {
    e.preventDefault()
    if (ocupado || !turno) return
    const errs: Record<string, string> = {}
    if (!normalizado) errs.contado = 'Escribe el efectivo que contaste en la caja, por ejemplo 704.00.'
    if (pideMotivo && !motivo.trim()) errs.motivo = 'El contado no coincide con el esperado: explica la diferencia.'
    setErrores(errs)
    if (Object.keys(errs).length > 0) {
      setError('Revisa los datos marcados. El turno sigue abierto.')
      return
    }
    setError(null)
    setOcupado(true)
    try {
      alCerrar(
        await api.post('/api/v1/taquilla/turnos/actual/cierre', {
          cuerpo: { efectivo_contado: normalizado!, ...(pideMotivo ? { motivo_diferencia: motivo.trim() } : {}) },
        }),
      )
    } catch (err) {
      if (err instanceof ErrorApi && err.codigo === 'VALIDACION') {
        setForzarMotivo(true)
        setErrores({ motivo: 'El contado no coincide con el esperado: explica la diferencia.' })
      }
      setError(mensajeCierre(err))
      setVuelta((v) => v + 1)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="panel-taquilla" aria-labelledby="titulo-cierre">
      <h2 id="titulo-cierre">Cierre con arqueo</h2>
      {falla ? (
        <ErrorConReintento error={falla} reintentar={() => setVuelta((v) => v + 1)} />
      ) : !turno ? (
        <Esqueleto filas={1} etiqueta="Calculando el arqueo" />
      ) : (
        <form className="seccion" onSubmit={cerrar} noValidate>
          <Arqueo turno={turno} />
          {error && (
            <p className="alerta error" role="alert">
              {error}
            </p>
          )}
          <div className="campo">
            <label htmlFor="taq-contado">Efectivo contado</label>
            <input
              id="taq-contado"
              inputMode="decimal"
              autoComplete="off"
              placeholder="0.00"
              value={contado}
              onChange={(e) => setContado(e.target.value)}
              aria-invalid={errores.contado ? true : undefined}
              aria-describedby={errores.contado ? 'taq-contado-error' : undefined}
            />
            {errores.contado && (
              <p className="error-campo" id="taq-contado-error">
                {errores.contado}
              </p>
            )}
          </div>
          {pideMotivo && (
            <div className="campo">
              <label htmlFor="taq-motivo">Motivo de la diferencia</label>
              <textarea
                id="taq-motivo"
                rows={3}
                value={motivo}
                onChange={(e) => setMotivo(e.target.value)}
                aria-invalid={errores.motivo ? true : undefined}
                aria-describedby={`taq-motivo-ayuda${errores.motivo ? ' taq-motivo-error' : ''}`}
              />
              <p className="ayuda" id="taq-motivo-ayuda">
                El contado no coincide con el esperado. La diferencia queda registrada y se avisa a finanzas.
              </p>
              {errores.motivo && (
                <p className="error-campo" id="taq-motivo-error">
                  {errores.motivo}
                </p>
              )}
            </div>
          )}
          <div className="acciones-venta">
            <button type="submit" className="boton" disabled={ocupado}>
              {ocupado ? 'Cerrando…' : 'Confirmar cierre'}
            </button>
            <button type="button" className="boton secundario" onClick={alCancelar}>
              Seguir vendiendo
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

export function TurnoCerrado({ turno, alAbrirOtro }: { turno: Turno; alAbrirOtro: () => void }) {
  return (
    <div className="seccion">
      <Titulo texto="Taquilla: turno cerrado">Turno cerrado</Titulo>
      <p role="status">
        Cerraste el turno{turno.cerrado_en ? ` a las ${hora(turno.cerrado_en)}` : ''}. Entrega el efectivo según el
        procedimiento de la sede.
      </p>
      <dl className="montos">
        <dt>Efectivo esperado</dt>
        <dd className="precio">{soles(turno.efectivo_esperado)}</dd>
        {turno.efectivo_contado !== null && (
          <>
            <dt>Efectivo contado</dt>
            <dd className="precio">{soles(turno.efectivo_contado)}</dd>
          </>
        )}
        {turno.diferencia !== null && (
          <>
            <dt>Diferencia</dt>
            <dd className="precio">{soles(turno.diferencia)}</dd>
          </>
        )}
        {turno.motivo_diferencia && (
          <>
            <dt>Motivo</dt>
            <dd>{turno.motivo_diferencia}</dd>
          </>
        )}
      </dl>
      <p>
        <button type="button" className="boton" onClick={alAbrirOtro}>
          Abrir un turno nuevo
        </button>
      </p>
    </div>
  )
}
