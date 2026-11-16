// Venta en taquilla en una sola pantalla ancha (E12 §3; RF-TAQ-01, 02, 06): función → asientos →
// tipos de entrada → cobro. El mapa es el de la web (mismos nombres accesibles, `role="grid"`) y se
// mantiene al día con el canal `funcion:<id>`. Venta anónima: no se envía cuenta; el correo de
// entrega es opcional y solo vive en la memoria de la pantalla.
import '../cliente/asientos/asientos.css'

import { useCallback, useEffect, useReducer, useRef, useState } from 'react'

import { api, ErrorApi } from '../../api/cliente'
import { CanalesEnVivo } from '../../api/sse'
import type { Apartado, Compra, CompraPagada, FuncionResumen, MapaFuncion } from '../../api/tipos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { useDatos } from '../../componentes/datos'
import { mensajeDeError } from '../../componentes/errores'
import { diaDeFecha, fechaLima, hora, soles } from '../../componentes/formatos'
import { formatoContador, interpretarRechazo, nivelContador, precioDe, reducir, segundosRestantes } from '../cliente/asientos/logica'
import { Leyenda, MapaAsientos } from '../cliente/asientos/Mapa'
import {
  COMPROBANTE_INICIAL,
  eleccionInicial,
  erroresComprobante,
  nombreTipo,
  pedidoCompra,
  type FormularioComprobante,
} from '../cliente/compra/logica'
import { Cobro } from './Cobro'
import { EntradasImprimibles } from './Imprimible'
import { ErrorMostrado, mensajeVenta, ordenarFunciones, teclaDe } from './logica'

/** Funciones del día de la sede del turno (la sede sale de la base, no de la pantalla). */
async function funcionesDelDia(sedeId: string, fecha: string, senal: AbortSignal): Promise<FuncionResumen[]> {
  const todas: FuncionResumen[] = []
  let cursor: string | null = null
  // Una sede tiene pocas decenas de funciones por día; el tope evita un ciclo sin fin.
  for (let i = 0; i < 10; i++) {
    const r: { items: FuncionResumen[]; cursor_siguiente: string | null } = await api.get('/api/v1/funciones', {
      consulta: { sede_id: sedeId, fecha, limite: 200, ...(cursor ? { cursor } : {}) },
      senal,
    })
    todas.push(...r.items)
    cursor = r.cursor_siguiente
    if (!cursor) break
  }
  return ordenarFunciones(todas)
}

export function Venta({ sedeId, alVender }: { sedeId: string; alVender: () => void }) {
  const [hoy] = useState(() => fechaLima(new Date()))
  const { carga, reintentar } = useDatos((s) => funcionesDelDia(sedeId, hoy, s), [sedeId, hoy])
  const [funcionId, setFuncionId] = useState<string | null>(null)
  const [vuelta, setVuelta] = useState(0)

  const funciones = carga.estado === 'listo' ? carga.datos : []
  const elegida = funciones.find((f) => f.id === funcionId) ?? null

  return (
    <div className="venta">
      <section className="paso-venta funciones-venta" aria-labelledby="titulo-funciones">
        <div className="cabecera-paso">
          <h2 id="titulo-funciones">
            1. Función <span className="meta">· {diaDeFecha(hoy)}</span>
          </h2>
          <button type="button" className="boton-enlace" onClick={reintentar}>
            Actualizar funciones
          </button>
        </div>
        {carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando las funciones del día" />}
        {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
        {carga.estado === 'listo' && funciones.length === 0 && (
          <Vacio titulo="No quedan funciones a la venta hoy">
            <p>Cuando se programen funciones para hoy en esta sede, aparecerán aquí.</p>
            <button type="button" className="boton secundario" onClick={reintentar}>
              Volver a buscar
            </button>
          </Vacio>
        )}
        {funciones.length > 0 && (
          <fieldset className="lista-funciones">
            <legend className="solo-lectores">Función</legend>
            {funciones.map((f, i) => (
              <label key={f.id} className="horario funcion-taquilla">
                <input
                  type="radio"
                  name="taq-funcion"
                  id={i === 0 ? 'taq-funcion' : undefined}
                  value={f.id}
                  checked={f.id === funcionId}
                  onChange={() => {
                    setFuncionId(f.id)
                    setVuelta((v) => v + 1)
                  }}
                  aria-keyshortcuts={i === 0 ? teclaDe('funcion') : undefined}
                />
                <strong>{hora(f.inicia_en)}</strong>
                <span>
                  Sala {f.sala.numero} · {f.pelicula.titulo}
                </span>
                <span>
                  {f.formato} · {f.disponibilidad.libres} libres
                </span>
              </label>
            ))}
          </fieldset>
        )}
      </section>
      {elegida ? (
        <VentaDeFuncion key={`${elegida.id}:${vuelta}`} funcion={elegida} alVender={alVender} />
      ) : (
        funciones.length > 0 && <p className="meta">Elige una función para ver su mapa de asientos.</p>
      )}
    </div>
  )
}

type Fase =
  | { tipo: 'eligiendo' }
  | { tipo: 'vendida'; compra: CompraPagada }
  | { tipo: 'terminada'; mensaje: string }

function VentaDeFuncion({ funcion, alVender }: { funcion: FuncionResumen; alVender: () => void }) {
  const [estado, despachar] = useReducer(reducir, null)
  const [falla, setFalla] = useState<unknown>(null)
  const [apartado, setApartado] = useState<Apartado | null>(null)
  const [compra, setCompra] = useState<Compra | null>(null)
  const [tipos, setTipos] = useState<Record<string, string>>({})
  const [comprobante, setComprobante] = useState<FormularioComprobante>(COMPROBANTE_INICIAL)
  const [pideDni, setPideDni] = useState(false)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [correo, setCorreo] = useState('')
  const [fase, setFase] = useState<Fase>({ tipo: 'eligiendo' })
  const [aviso, setAviso] = useState<{ clase: 'error' | 'info'; texto: string } | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [verComprobante, setVerComprobante] = useState(false)
  const [ahora, setAhora] = useState(() => Date.now())
  const [desfase, setDesfase] = useState(0)
  const refrescar = useRef<() => Promise<void>>(async () => {})
  // El mapa de taquilla no trae `mi_apartado` (es del cajero, no de una cuenta): se conserva aquí
  // para que una instantánea no vuelva a dejar elegir asientos con la venta a medias.
  const mio = useRef<MapaFuncion['mi_apartado']>(null)

  useEffect(() => {
    let vigente = true
    const control = new AbortController()
    let vivo: CanalesEnVivo | null = null
    const pedir = async () => {
      const mapa = await api.get('/api/v1/funciones/{funcion_id}/mapa', { ruta: { funcion_id: funcion.id }, senal: control.signal })
      if (vigente) despachar({ tipo: 'instantanea', mapa: { ...mapa, mi_apartado: mio.current ?? mapa.mi_apartado }, recibidoMs: Date.now() })
    }
    refrescar.current = () => pedir().catch(() => {})
    pedir().then(
      () => {
        if (!vigente) return
        vivo = new CanalesEnVivo({
          canales: [`funcion:${funcion.id}`],
          instantanea: pedir,
          alMensaje: (m) => {
            if (m.tipo === 'asientos.cambiados' && Array.isArray(m.datos.cambios)) {
              despachar({ tipo: 'cambios', cambios: m.datos.cambios as { asiento_id: string; estado: string; version: number }[] })
            } else if (m.tipo === 'funcion.cancelada') {
              setAviso({ clase: 'error', texto: 'Esta función se canceló. No se puede vender. Elige otra función.' })
            }
          },
        })
        vivo.abrir()
      },
      (e: unknown) => {
        if (vigente) setFalla(e)
      },
    )
    return () => {
      vigente = false
      control.abort()
      vivo?.cerrar()
    }
  }, [funcion.id])

  // Si el cajero cambia de función o sale con asientos apartados y sin cobrar, se liberan: un
  // apartado activo del turno impide cerrarlo (E09 §17.2). Con la compra creada también se puede
  // (E07 §6: pasa a `expirada` si no hay pago en proceso); si lo hay, el servidor lo rechaza.
  const pendiente = useRef<string | null>(null)
  useEffect(() => {
    pendiente.current = apartado?.id ?? null
  }, [apartado])
  useEffect(
    () => () => {
      const apartadoId = pendiente.current
      if (apartadoId) void api.delete('/api/v1/apartados/{apartado_id}', { ruta: { apartado_id: apartadoId } }).catch(() => {})
    },
    [],
  )

  // Contador del apartado (E12 §1.3) con la hora del servidor.
  const reiniciar = useCallback(() => {
    mio.current = null
    setApartado(null)
    setCompra(null)
    setTipos({})
    setComprobante(COMPROBANTE_INICIAL)
    setPideDni(false)
    setErrores({})
    setCorreo('')
    despachar({ tipo: 'liberado' })
    void refrescar.current()
  }, [])

  // Al vencer, los asientos ya quedaron libres en el servidor: se empieza de nuevo (E12 §6).
  useEffect(() => {
    if (!apartado) return
    const t = setInterval(() => {
      const ms = Date.now()
      setAhora(ms)
      if (segundosRestantes(apartado.vence_en, ms, desfase) === 0) {
        reiniciar()
        setAviso({ clase: 'error', texto: mensajeDeError(new ErrorApi(410, 'APARTADO_VENCIDO', null, {})) })
      }
    }, 1000)
    return () => clearInterval(t)
  }, [apartado, desfase, reiniciar])
  const restantes = apartado ? segundosRestantes(apartado.vence_en, ahora, desfase) : 0


  async function apartar(): Promise<Apartado> {
    if (apartado) return apartado
    if (!estado || estado.seleccion.length === 0) throw new ErrorMostrado('Elige al menos un asiento en el mapa. No se cobró nada.')
    try {
      const ap = await api.post('/api/v1/apartados', { cuerpo: { funcion_id: funcion.id, asiento_ids: estado.seleccion } })
      const recibido = Date.now()
      const creado = Date.parse(ap.creado_en)
      mio.current = { id: ap.id, vence_en: ap.vence_en, asiento_ids: ap.asientos.map((a) => a.asiento_id) }
      despachar({ tipo: 'apartado', apartado: ap, recibidoMs: recibido })
      setDesfase(Number.isNaN(creado) ? 0 : creado - recibido)
      setAhora(recibido)
      setApartado(ap)
      setTipos((t) => eleccionInicial(ap, t))
      return ap
    } catch (e) {
      const r = interpretarRechazo(e, estado)
      despachar({ tipo: 'rechazo', perdidos: r.perdidos, aislados: r.aislados })
      if (r.refrescar) void refrescar.current()
      throw new ErrorMostrado(e instanceof ErrorApi && e.codigo === 'ASIENTO_NO_DISPONIBLE' ? r.mensaje : mensajeVenta(e))
    }
  }

  async function preparar(): Promise<Compra> {
    if (compra) return compra
    const errs = erroresComprobante(comprobante, pideDni)
    if (errs.dni && pideDni && !comprobante.dni.trim()) errs.dni = 'Para una boleta de este monto se necesita el DNI del comprador.'
    setErrores(errs)
    if (Object.keys(errs).length > 0) throw new ErrorMostrado('Revisa los datos del comprobante. No se cobró nada.')
    const ap = await apartar()
    const eleccion = eleccionInicial(ap, tipos)
    try {
      const c = await api.post('/api/v1/compras', {
        cuerpo: { ...pedidoCompra(ap, eleccion, comprobante), correo_entrega: correo.trim() || null },
      })
      setCompra(c)
      return c
    } catch (e) {
      if (e instanceof ErrorApi && e.codigo === 'DOCUMENTO_REQUERIDO') {
        setPideDni(true)
        setErrores({ dni: 'Para una boleta de este monto se necesita el DNI del comprador.' })
      }
      if (e instanceof ErrorApi && e.codigo === 'APARTADO_VENCIDO') reiniciar()
      throw new ErrorMostrado(mensajeVenta(e))
    }
  }

  async function verTotal() {
    if (ocupado) return
    setOcupado(true)
    setAviso(null)
    try {
      await preparar()
    } catch (e) {
      setAviso({ clase: 'error', texto: e instanceof ErrorMostrado ? e.message : mensajeVenta(e) })
    } finally {
      setOcupado(false)
    }
  }

  async function cancelar() {
    if (ocupado) return
    if (!apartado) {
      despachar({ tipo: 'elegir', ids: [] })
      return
    }
    setOcupado(true)
    try {
      await api.delete('/api/v1/apartados/{apartado_id}', { ruta: { apartado_id: apartado.id } })
      reiniciar()
      setAviso({ clase: 'info', texto: 'Venta cancelada. Los asientos quedaron libres y no se cobró nada.' })
    } catch (e) {
      if (e instanceof ErrorApi && e.codigo === 'NO_ENCONTRADO') reiniciar()
      else setAviso({ clase: 'error', texto: mensajeDeError(e) })
    } finally {
      setOcupado(false)
    }
  }

  function nuevaVenta() {
    reiniciar()
    setAviso(null)
    setFase({ tipo: 'eligiendo' })
  }

  if (falla) return <ErrorConReintento error={falla} reintentar={() => window.location.reload()} />
  if (!estado) return <Esqueleto filas={2} etiqueta="Cargando el mapa de asientos" />

  const seleccion = apartado ? apartado.asientos.map((a) => a.asiento_id) : estado.seleccion
  const fijo = compra !== null

  return (
    <div className="venta-funcion">
      <section className="paso-venta" aria-labelledby="titulo-asientos">
        <div className="cabecera-paso">
          <h2 id="titulo-asientos">2. Asientos · Sala {funcion.sala.numero}</h2>
          <span className="meta">
            {funcion.pelicula.titulo} · {hora(funcion.inicia_en)}
          </span>
        </div>
        <Leyenda />
        <div id="taq-mapa">
          <MapaAsientos estado={estado} alternar={(id) => despachar({ tipo: 'alternar', id })} />
        </div>
      </section>

      <section className="paso-venta panel-cobro" aria-labelledby="titulo-cobro">
        <h2 id="titulo-cobro">3. Entradas y cobro</h2>
        {fase.tipo === 'vendida' ? (
          <div className="resultado-venta">
            <p className="alerta info" role="status">
              Venta completada. Entrega las entradas al cliente.
            </p>
            <dl className="montos">
              <dt>Total</dt>
              <dd className="precio">{soles(fase.compra.total)}</dd>
              {fase.compra.vuelto !== undefined && (
                <>
                  <dt>Vuelto</dt>
                  <dd className="precio vuelto">{soles(fase.compra.vuelto)}</dd>
                </>
              )}
            </dl>
            <EntradasImprimibles compra={fase.compra} titulo="Compra" />
            <button type="button" className="boton ancho" onClick={nuevaVenta}>
              Nueva venta
            </button>
          </div>
        ) : fase.tipo === 'terminada' ? (
          <div className="seccion">
            <p className="alerta error" role="alert">
              {fase.mensaje}
            </p>
            <button type="button" className="boton ancho" onClick={nuevaVenta}>
              Nueva venta
            </button>
          </div>
        ) : (
          <>
            {seleccion.length === 0 ? (
              <p className="meta">Elige los asientos en el mapa (flechas y Enter, o con el ratón).</p>
            ) : (
              <ul className="lista-taquilla">
                {seleccion.map((id) => {
                  const a = estado.porId.get(id)
                  const enAp = apartado?.asientos.find((x) => x.asiento_id === id)
                  const etiqueta = enAp?.etiqueta ?? a?.etiqueta ?? ''
                  if (!enAp) {
                    const precio = a ? precioDe(a, estado.precios) : null
                    return (
                      <li key={id}>
                        <span>Asiento {etiqueta}</span>
                        {precio && <span className="precio">{soles(precio)}</span>}
                      </li>
                    )
                  }
                  const tipo = tipos[id] ?? enAp.tipos_permitidos[0] ?? 'adulto'
                  return (
                    <li key={id}>
                      <label htmlFor={`taq-tipo-${id}`}>Tipo de entrada, asiento {etiqueta}</label>
                      <select
                        id={`taq-tipo-${id}`}
                        value={tipo}
                        disabled={fijo}
                        onChange={(e) => setTipos({ ...tipos, [id]: e.target.value })}
                      >
                        {enAp.tipos_permitidos.map((t) => (
                          <option key={t} value={t}>
                            {nombreTipo(t)}
                            {enAp.precios_por_tipo[t] ? ` · ${soles(enAp.precios_por_tipo[t])}` : ''}
                          </option>
                        ))}
                      </select>
                    </li>
                  )
                })}
              </ul>
            )}
            {apartado && (
              <p className={`contador${nivelContador(restantes) === 'urgente' ? ' urgente' : ''}`}>
                Asientos apartados por <strong>{formatoContador(restantes)}</strong> (hasta las {hora(apartado.vence_en)})
              </p>
            )}
            <details
              className="comprobante-taquilla"
              open={verComprobante || pideDni || Object.keys(errores).length > 0}
              onToggle={(e) => setVerComprobante(e.currentTarget.open)}
            >
              <summary>Comprobante y entrega (opcional)</summary>
              <fieldset disabled={fijo}>
                <legend className="solo-lectores">Comprobante</legend>
                <label className="opcion">
                  <input
                    type="radio"
                    name="taq-comprobante"
                    checked={comprobante.tipo === 'boleta'}
                    onChange={() => setComprobante({ ...comprobante, tipo: 'boleta' })}
                  />
                  Boleta
                </label>
                <label className="opcion">
                  <input
                    type="radio"
                    name="taq-comprobante"
                    checked={comprobante.tipo === 'factura'}
                    onChange={() => setComprobante({ ...comprobante, tipo: 'factura' })}
                  />
                  Factura
                </label>
                {comprobante.tipo === 'boleta' ? (
                  <CampoTexto
                    id="taq-dni"
                    etiqueta={pideDni ? 'DNI del comprador' : 'DNI del comprador (opcional)'}
                    valor={comprobante.dni}
                    cambiar={(v) => setComprobante({ ...comprobante, dni: v })}
                    error={errores.dni}
                    numerico
                  />
                ) : (
                  <>
                    <CampoTexto id="taq-ruc" etiqueta="RUC" valor={comprobante.ruc} cambiar={(v) => setComprobante({ ...comprobante, ruc: v })} error={errores.ruc} numerico />
                    <CampoTexto
                      id="taq-razon"
                      etiqueta="Razón social"
                      valor={comprobante.razonSocial}
                      cambiar={(v) => setComprobante({ ...comprobante, razonSocial: v })}
                      error={errores.razon_social}
                    />
                  </>
                )}
                <CampoTexto
                  id="taq-correo"
                  etiqueta="Correo para enviar las entradas (opcional)"
                  valor={correo}
                  cambiar={setCorreo}
                  tipo="email"
                />
              </fieldset>
            </details>
            <div className="acciones-venta">
              {!fijo && (
                <button type="button" className="boton secundario" onClick={() => void verTotal()} disabled={ocupado || seleccion.length === 0}>
                  {apartado ? 'Ver total' : 'Apartar y ver total'}
                </button>
              )}
              {(apartado || estado.seleccion.length > 0) && (
                <button type="button" className="boton secundario" onClick={() => void cancelar()} disabled={ocupado}>
                  {apartado ? 'Cancelar venta' : 'Quitar selección'}
                </button>
              )}
            </div>
            {aviso && (
              <p className={`alerta ${aviso.clase}`} role={aviso.clase === 'error' ? 'alert' : 'status'}>
                {aviso.texto}
              </p>
            )}
            <Cobro
              compra={compra}
              preparar={preparar}
              prefijo="taq"
              atajos
              deshabilitado={seleccion.length === 0}
              alCompletar={(c) => {
                // El apartado se consumió con la compra: ya no hay nada que liberar ni que vencer.
                mio.current = null
                setApartado(null)
                setCompra(null)
                setFase({ tipo: 'vendida', compra: c })
                setAviso(null)
                void refrescar.current()
                alVender()
              }}
              alTerminar={(mensaje) => {
                setFase({ tipo: 'terminada', mensaje })
                reiniciar()
              }}
            />
          </>
        )}
      </section>
    </div>
  )
}

function CampoTexto(props: {
  id: string
  etiqueta: string
  valor: string
  cambiar: (v: string) => void
  error?: string
  numerico?: boolean
  tipo?: string
}) {
  return (
    <div className="campo">
      <label htmlFor={props.id}>{props.etiqueta}</label>
      <input
        id={props.id}
        type={props.tipo ?? 'text'}
        inputMode={props.numerico ? 'numeric' : undefined}
        autoComplete="off"
        value={props.valor}
        onChange={(e) => props.cambiar(e.target.value)}
        aria-invalid={props.error ? true : undefined}
        aria-describedby={props.error ? `${props.id}-error` : undefined}
      />
      {props.error && (
        <p className="error-campo" id={`${props.id}-error`}>
          {props.error}
        </p>
      )}
    </div>
  )
}
