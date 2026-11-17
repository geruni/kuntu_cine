// Paso 2 del flujo de compra (E12 §2): elegir asientos en el mapa o aceptar una sugerencia y
// apartarlos. El mapa se mantiene al día con el canal `funcion:<id>` (E08 §3.3): la instantánea
// HTTP es la verdad y los mensajes en vivo solo la adelantan.
import './asientos.css'

import { useCallback, useEffect, useReducer, useRef, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import { api, ErrorApi } from '../../../api/cliente'
import { CanalesEnVivo } from '../../../api/sse'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { guardarEnCurso } from '../compra/logica'
import { pedirTurnoDeFuncion, rutaFila } from '../fila/turno'
import {
  contadorEnPalabras,
  etiquetasDe,
  formatoContador,
  interpretarRechazo,
  MAX_SELECCION,
  mensajeSugerencia,
  nivelContador,
  normalizarPresupuesto,
  precioDe,
  reducir,
  segundosRestantes,
  vistaDe,
  type EstadoMapa,
} from './logica'
import { Leyenda, MapaAsientos } from './Mapa'

const OPERACIONES = [
  'GET /api/v1/funciones/{funcion_id}/mapa',
  'POST /api/v1/funciones/{funcion_id}/sugerencias',
  'POST /api/v1/apartados',
  'DELETE /api/v1/apartados/{apartado_id}',
  'POST /api/v1/filas/{ambito}/turnos',
] as const

/** Lo que la ficha (paso 1) pasa al navegar, para mostrar qué función es. Es opcional. */
export interface FuncionElegida {
  pelicula_id: string
  titulo: string
  inicia_en: string
  sede: string
  sala: number
}

const lista = new Intl.ListFormat('es', { style: 'long', type: 'conjunction' })
const esPase = (e: unknown) => e instanceof ErrorApi && e.codigo === 'PASE_REQUERIDO'

export function Asientos() {
  const { id = '' } = useParams()
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <PantallaAsientos key={id} funcionId={id} />
    </ExigeSesion>
  )
}

interface Aviso {
  clase: 'error' | 'info' | 'exito'
  texto: string
  /** `ASIENTO_AISLADO`: asientos que la persona puede sumar para corregir. */
  incluir?: string[]
}

function PantallaAsientos({ funcionId }: { funcionId: string }) {
  const [estado, despachar] = useReducer(reducir, null)
  const [falla, setFalla] = useState<unknown>(null)
  const [sinPase, setSinPase] = useState(false)
  const [agotada, setAgotada] = useState(false)
  const [pidiendoTurno, setPidiendoTurno] = useState(false)
  /** El turno automático se pide una sola vez por pantalla: si tras él sigue sin pase, se muestra el aviso. */
  const turnoPedido = useRef(false)
  const entrar = useRef<(senal?: AbortSignal) => Promise<void>>(async () => {})
  const [cancelada, setCancelada] = useState(false)
  const [vencido, setVencido] = useState(false)
  const [aviso, setAviso] = useState<Aviso | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [comoLista, setComoLista] = useState(false)
  const [vuelta, setVuelta] = useState(0)
  const refrescar = useRef<() => Promise<void>>(async () => {})
  const funcion = (useLocation().state as FuncionElegida | null) ?? null
  const navegar = useNavigate()

  /** Paso 3 (E12 §2). Lo que necesita sobrevive a una recarga en sessionStorage. */
  const continuar = useCallback(
    (apartadoId: string, desfaseMs: number) => {
      guardarEnCurso(sessionStorage, {
        apartadoId,
        funcionId,
        desfaseMs,
        ...(funcion ? { titulo: `${funcion.titulo} · ${diaYHora(funcion.inicia_en)} · ${funcion.sede} · Sala ${funcion.sala}`, peliculaId: funcion.pelicula_id } : {}),
      })
      void navegar('/compra/entradas')
    },
    [funcion, funcionId, navegar],
  )

  // Va antes del efecto del mapa: así este ya encuentra la versión al día.
  useEffect(() => {
    entrar.current = entrarALaFila
  })

  useEffect(() => {
    let vigente = true
    const control = new AbortController()
    let vivo: CanalesEnVivo | null = null
    const pedir = async () => {
      const mapa = await api.get('/api/v1/funciones/{funcion_id}/mapa', {
        ruta: { funcion_id: funcionId },
        senal: control.signal,
      })
      if (vigente) despachar({ tipo: 'instantanea', mapa, recibidoMs: Date.now() })
    }
    const quedoSinPase = () => {
      if (!vigente) return
      setSinPase(true)
      vivo?.cerrar()
    }
    refrescar.current = () =>
      pedir().catch((e: unknown) => {
        if (esPase(e)) quedoSinPase()
      })

    pedir().then(
      () => {
        if (!vigente) return
        vivo = new CanalesEnVivo({
          canales: [`funcion:${funcionId}`],
          instantanea: async () => {
            try {
              await pedir()
            } catch (e) {
              // Sin pase no hay instantánea que esperar: se deja de escuchar (E08 §3.3 regla 6).
              if (esPase(e)) return quedoSinPase()
              throw e
            }
          },
          alMensaje: (m) => {
            if (m.tipo === 'asientos.cambiados' && Array.isArray(m.datos.cambios)) {
              despachar({ tipo: 'cambios', cambios: m.datos.cambios as { asiento_id: string; estado: string; version: number }[] })
            } else if (m.tipo === 'funcion.cancelada') {
              setCancelada(true)
            }
          },
          alFin: (motivo) => {
            if (motivo === 'pase_vencido') quedoSinPase()
          },
        })
        vivo.abrir()
      },
      (e: unknown) => {
        if (!vigente) return
        if (!esPase(e)) return setFalla(e)
        // Sin pase al llegar: se pide turno (E12 §2). Si no hace falta esperar, el mapa se carga
        // sin que la persona vea la fila; si hay que esperar, va a la sala de espera.
        if (turnoPedido.current) return setSinPase(true)
        turnoPedido.current = true
        void entrar.current(control.signal)
      },
    )
    return () => {
      vigente = false
      control.abort()
      vivo?.cerrar()
    }
  }, [funcionId, vuelta])

  /** Pide turno para esta función: admitido → recarga el mapa; si hay espera → sala de espera. */
  async function entrarALaFila(senal?: AbortSignal) {
    setPidiendoTurno(true)
    try {
      const r = await pedirTurnoDeFuncion(funcionId, senal)
      if (senal?.aborted) return
      if (r.tipo === 'admitido') {
        setSinPase(false)
        setVuelta((v) => v + 1)
      } else if (r.tipo === 'esperar') {
        void navegar(rutaFila(r.ambito, funcionId), { replace: true, state: funcion })
      } else if (r.tipo === 'agotada') {
        setAgotada(true)
      } else {
        setSinPase(true)
      }
    } catch (e) {
      if (senal?.aborted) return
      setFalla(e)
    } finally {
      setPidiendoTurno(false)
    }
  }

  const alternar = useCallback((id: string) => despachar({ tipo: 'alternar', id }), [])

  async function apartar() {
    if (!estado || estado.seleccion.length === 0 || ocupado) return
    setOcupado(true)
    setAviso(null)
    try {
      const ap = await api.post('/api/v1/apartados', {
        cuerpo: { funcion_id: funcionId, asiento_ids: estado.seleccion },
      })
      const recibidoMs = Date.now()
      despachar({ tipo: 'apartado', apartado: ap, recibidoMs })
      // El mismo desfase que usa el contador del mapa (creado_en es la hora del servidor).
      const creado = Date.parse(ap.creado_en)
      continuar(ap.id, Number.isNaN(creado) ? 0 : creado - recibidoMs)
    } catch (e) {
      const r = interpretarRechazo(e, estado)
      if (r.sinPase) {
        setSinPase(true)
        return
      }
      despachar({ tipo: 'rechazo', perdidos: r.perdidos, aislados: r.aislados })
      setAviso({ clase: 'error', texto: r.mensaje, incluir: r.aislados })
      if (r.refrescar) void refrescar.current()
    } finally {
      setOcupado(false)
    }
  }

  async function liberar() {
    const mio = estado?.miApartado
    if (!mio || ocupado) return
    setOcupado(true)
    setAviso(null)
    try {
      await api.delete('/api/v1/apartados/{apartado_id}', { ruta: { apartado_id: mio.id } })
      despachar({ tipo: 'liberado' })
      setAviso({ clase: 'info', texto: 'Liberamos tus asientos. No se hizo ningún cobro. Puedes elegir otros.' })
    } catch (e) {
      // Ya no existe o venció mientras tanto: para la persona, el resultado es el mismo.
      if (e instanceof ErrorApi && e.codigo === 'NO_ENCONTRADO') despachar({ tipo: 'liberado' })
      else setAviso({ clase: 'error', texto: mensajeDeError(e) })
    } finally {
      setOcupado(false)
      void refrescar.current()
    }
  }

  const alVencer = useCallback(() => setVencido(true), [])

  function volverAElegir() {
    setVencido(false)
    setAviso(null)
    despachar({ tipo: 'liberado' })
    void refrescar.current()
  }

  const volver = funcion ? `/pelicula/${funcion.pelicula_id}` : '/'
  const cabecera = (
    <>
      <p className="meta">
        <Link to={volver}>‹ {funcion ? funcion.titulo : 'Cartelera'}</Link> · Paso 2 de 5
      </p>
      <Titulo texto="Asientos">Elige tus asientos</Titulo>
      {funcion && (
        <p className="meta">
          {diaYHora(funcion.inicia_en)} · {funcion.sede} · Sala {funcion.sala}
        </p>
      )}
      <p className="meta">
        ¿No encuentras lugar? <Link to={`/funcion/${funcionId}/reventa`}>Ver entradas en reventa</Link>
      </p>
    </>
  )

  if (agotada) {
    return (
      <>
        {cabecera}
        <div className="vacio" role="status">
          <h2>Preventa agotada</h2>
          <p>{mensajeDeError(new ErrorApi(409, 'FILA_AGOTADA', null, {}))}</p>
          <Link to={volver} className="boton secundario">
            Volver a la película
          </Link>
        </div>
      </>
    )
  }
  if (sinPase) {
    // PASE_REQUERIDO a mitad de la compra (el pase venció): vuelve a la fila con un turno nuevo,
    // al final (E09 §6.2). En `general` sin congestión eso es entrar de inmediato.
    return (
      <>
        {cabecera}
        <div className="estado-error" role="alert">
          <p>{mensajeDeError(new ErrorApi(403, 'PASE_REQUERIDO', null, {}))}</p>
          <button type="button" className="boton" disabled={pidiendoTurno} onClick={() => void entrarALaFila()}>
            {pidiendoTurno ? 'Volviendo a la fila…' : 'Volver a la fila'}
          </button>
          <Link to={volver}>Volver a la película</Link>
        </div>
      </>
    )
  }
  if (falla) {
    return (
      <>
        {cabecera}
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
  if (!estado) {
    return (
      <>
        {cabecera}
        <Esqueleto filas={4} etiqueta="Cargando el mapa de asientos" />
      </>
    )
  }

  const elegidos = etiquetasDe(estado, estado.seleccion)
  return (
    <>
      {cabecera}
      {cancelada && (
        <div className="alerta error" role="alert">
          Esta función fue cancelada. No se hizo ningún cobro. Elige otro horario en la cartelera.
        </div>
      )}

      <div className="solo-lectores" aria-live="polite" aria-atomic="true">
        {estado.anuncio}
      </div>

      {estado.miApartado && (
        <section className="panel-apartado" aria-labelledby="titulo-apartado">
          <h2 id="titulo-apartado">Tus asientos apartados</h2>
          <p>{lista.format(etiquetasDe(estado, estado.miApartado.asiento_ids))}</p>
          {vencido ? (
            <div className="alerta error" role="alert">
              <p>{mensajeDeError(new ErrorApi(410, 'APARTADO_VENCIDO', null, {}))}</p>
              <button type="button" className="boton" onClick={volverAElegir}>
                Volver a elegir
              </button>
            </div>
          ) : (
            <>
              <Contador venceEn={estado.miApartado.vence_en} desfaseMs={estado.desfaseMs} alVencer={alVencer} />
              <button
                type="button"
                className="boton ancho"
                onClick={() => {
                  const mio = estado.miApartado
                  if (mio) continuar(mio.id, estado.desfaseMs)
                }}
              >
                Continuar
              </button>
              <button type="button" className="boton secundario" onClick={liberar} disabled={ocupado}>
                Liberar asientos
              </button>
            </>
          )}
        </section>
      )}

      {aviso && (
        <div
          id="aviso-asientos"
          className={`alerta ${aviso.clase === 'error' ? 'error' : 'info'}`}
          role={aviso.clase === 'error' ? 'alert' : 'status'}
        >
          <p>{aviso.texto}</p>
          {aviso.incluir && aviso.incluir.length > 0 && (
            <button
              type="button"
              className="boton secundario"
              onClick={() => {
                despachar({ tipo: 'elegir', ids: [...estado.seleccion, ...(aviso.incluir ?? [])] })
                setAviso(null)
              }}
            >
              Incluir {lista.format(etiquetasDe(estado, aviso.incluir))}
            </button>
          )}
        </div>
      )}

      {!estado.miApartado && (
        <Sugerir
          funcionId={funcionId}
          alSugerir={(ids, texto) => {
            despachar({ tipo: 'elegir', ids })
            setAviso({ clase: 'info', texto })
          }}
          alFallar={(texto) => setAviso({ clase: 'error', texto })}
          alPerderPase={() => setSinPase(true)}
        />
      )}

      <section className="seccion" aria-labelledby="titulo-mapa">
        <div className="cabecera-mapa">
          <h2 id="titulo-mapa">Mapa de la sala</h2>
          <button type="button" className="boton-enlace" aria-pressed={comoLista} onClick={() => setComoLista((v) => !v)}>
            {comoLista ? 'Ver el mapa' : 'Ver como lista'}
          </button>
        </div>
        <Leyenda />
        {comoLista ? (
          <ListaAsientos estado={estado} alternar={alternar} />
        ) : (
          <MapaAsientos estado={estado} alternar={alternar} descripcionMarcas={aviso ? 'aviso-asientos' : undefined} />
        )}
      </section>

      {!estado.miApartado && (
        <div className="barra-seleccion">
          <p aria-live="polite">
            {elegidos.length === 0
              ? `Elige hasta ${MAX_SELECCION} asientos.`
              : `Elegiste ${elegidos.length === 1 ? 'el asiento' : `${elegidos.length} asientos`}: ${lista.format(elegidos)}.`}
          </p>
          <button type="button" className="boton" onClick={apartar} disabled={elegidos.length === 0 || ocupado}>
            {ocupado ? 'Apartando…' : 'Apartar'}
          </button>
        </div>
      )}
    </>
  )
}

/** Contador hasta `vence_en` (E12 §1.3). A los 60 s cambia de color y se anuncia una vez. */
function Contador({ venceEn, desfaseMs, alVencer }: { venceEn: string; desfaseMs: number; alVencer: () => void }) {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setAhora(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const segundos = segundosRestantes(venceEn, ahora, desfaseMs)
  const nivel = nivelContador(segundos)
  useEffect(() => {
    if (nivel === 'vencido') alVencer()
  }, [nivel, alVencer])
  return (
    <div className={`contador ${nivel}`}>
      {/* Ya se anuncia con el `role="status"` de abajo; esto es solo para quien mira. */}
      {nivel === 'urgente' && (
        <span className="contador-aviso" aria-hidden="true">
          ¡Último minuto!
        </span>
      )}
      <p role="timer" aria-label={`Tiempo restante: ${contadorEnPalabras(segundos)}`}>
        Tiempo para completar la compra: <strong>{formatoContador(segundos)}</strong>
      </p>
      <p role="status" className="solo-lectores">
        {nivel === 'urgente' ? 'Queda menos de 1 minuto para que tus asientos apartados queden libres.' : ''}
      </p>
    </div>
  )
}

/** "Sugerir asientos" (E12 §4, alternativa al mapa; RF-CLI-04). No aparta: elige en el mapa. */
function Sugerir({
  funcionId,
  alSugerir,
  alFallar,
  alPerderPase,
}: {
  funcionId: string
  alSugerir: (ids: string[], texto: string) => void
  alFallar: (texto: string) => void
  alPerderPase: () => void
}) {
  const [cantidad, setCantidad] = useState(2)
  const [preferencia, setPreferencia] = useState<'centro' | 'pasillo'>('centro')
  const [presupuesto, setPresupuesto] = useState('')
  const [errorPresupuesto, setErrorPresupuesto] = useState(false)
  const [pidiendo, setPidiendo] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const monto = normalizarPresupuesto(presupuesto)
    if (monto === undefined) {
      setErrorPresupuesto(true)
      return
    }
    setErrorPresupuesto(false)
    setPidiendo(true)
    try {
      const r = await api.post('/api/v1/funciones/{funcion_id}/sugerencias', {
        ruta: { funcion_id: funcionId },
        cuerpo: { cantidad, preferencia, presupuesto: monto },
      })
      if (r.motivo !== null) alFallar(mensajeSugerencia(r.motivo, cantidad))
      else
        alSugerir(
          r.asiento_ids,
          `Te sugerimos ${cantidad === 1 ? 'un asiento' : `${cantidad} asientos juntos`}; ya están marcados en el mapa. Total para adultos: ${soles(r.total_adulto)}. Pulsa "Apartar" para guardarlos.`,
        )
    } catch (err) {
      if (esPase(err)) alPerderPase()
      else {
        const maximo = err instanceof ErrorApi && typeof err.datos.maximo === 'number' ? err.datos.maximo : undefined
        alFallar(mensajeDeError(err, { maximo, porCompra: true }))
      }
    } finally {
      setPidiendo(false)
    }
  }

  return (
    <details className="sugerir">
      <summary>Sugerir asientos</summary>
      <form className="formulario-sugerir" onSubmit={enviar} noValidate>
        <div className="campo">
          <label htmlFor="sugerir-cantidad">Cuántos asientos</label>
          <select id="sugerir-cantidad" value={cantidad} onChange={(e) => setCantidad(Number(e.target.value))}>
            {Array.from({ length: MAX_SELECCION }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <fieldset className="campo">
          <legend>Prefiero</legend>
          <label className="opcion">
            <input type="radio" name="preferencia" checked={preferencia === 'centro'} onChange={() => setPreferencia('centro')} />
            Al centro
          </label>
          <label className="opcion">
            <input type="radio" name="preferencia" checked={preferencia === 'pasillo'} onChange={() => setPreferencia('pasillo')} />
            Junto al pasillo
          </label>
        </fieldset>
        <div className="campo">
          <label htmlFor="sugerir-presupuesto">Presupuesto total para adultos (opcional)</label>
          <input
            id="sugerir-presupuesto"
            inputMode="decimal"
            autoComplete="off"
            placeholder="S/ 50.00"
            value={presupuesto}
            aria-invalid={errorPresupuesto}
            aria-describedby={errorPresupuesto ? 'sugerir-presupuesto-error' : undefined}
            onChange={(e) => setPresupuesto(e.target.value)}
          />
          {errorPresupuesto && (
            <span id="sugerir-presupuesto-error" className="error-campo">
              Escribe un monto como 50 o 50.00.
            </span>
          )}
        </div>
        <button type="submit" className="boton" disabled={pidiendo}>
          {pidiendo ? 'Buscando…' : 'Sugerir'}
        </button>
      </form>
    </details>
  )
}

/** Vista de lista por filas (E12 §4, alternativa al mapa). */
function ListaAsientos({ estado, alternar }: { estado: EstadoMapa; alternar: (id: string) => void }) {
  return (
    <div className="lista-asientos">
      {estado.filas.map((fila) => {
        const asientos = estado.asientos.filter((a) => a.fila === fila)
        if (asientos.length === 0) return null
        return (
          <fieldset key={fila}>
            <legend>Fila {fila}</legend>
            {asientos.map((a) => {
              const vista = vistaDe(estado, a.id)
              const elegible = (vista === 'libre' || vista === 'seleccionado') && !estado.miApartado
              const precio = precioDe(a, estado.precios)
              const texto =
                vista === 'libre' || vista === 'seleccionado'
                  ? precio
                    ? soles(precio)
                    : 'libre'
                  : vista === 'mio'
                    ? 'apartado por ti'
                    : vista === 'apartado'
                      ? 'apartado por otra persona'
                      : vista === 'vendido'
                        ? 'vendido'
                        : 'no disponible'
              return (
                <label key={a.id} className="casilla">
                  <input
                    type="checkbox"
                    checked={vista === 'seleccionado' || vista === 'mio'}
                    disabled={!elegible}
                    onChange={() => alternar(a.id)}
                  />
                  <span>
                    Asiento {a.numero} · {texto}
                    {a.tipo === 'silla_ruedas' && ' · espacio para silla de ruedas'}
                    {a.tipo === 'acompanante' && ' · para acompañante'}
                  </span>
                </label>
              )
            })}
          </fieldset>
        )
      })}
    </div>
  )
}
