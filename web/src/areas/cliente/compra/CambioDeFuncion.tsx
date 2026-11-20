// Cambio a otra función de la misma película tras una cancelación (RN-29, S-21; E09 §8). La persona
// elige el horario y, en el mapa de T-020, tantos asientos como entradas anuladas; el servidor
// valida y emite las entradas nuevas sin cobro. Con una opción pendiente el cliente puede ver el
// mapa de cualquier función de esa película sin pase (duda 251).
import '../asientos/asientos.css'

import { useEffect, useId, useReducer, useState } from 'react'

import { api, ErrorApi } from '../../../api/cliente'
import type { Compra, OpcionCancelacion } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, fechaLima, hora, idioma } from '../../../componentes/formatos'
import { etiquetasDe, reducir } from '../asientos/logica'
import { Leyenda, MapaAsientos } from '../asientos/Mapa'
import { destinosDeCambio, errorDeCambio, sedesYDias } from '../reventa/logica'
import { Desplazable } from '../../../componentes/Desplazable'

const lista = new Intl.ListFormat('es', { style: 'long', type: 'conjunction' })

export function CambioDeFuncion({
  compra,
  opcion,
  alVolver,
  alCambiar,
}: {
  compra: Compra
  opcion: OpcionCancelacion
  alVolver: () => void
  alCambiar: () => void
}) {
  const id = useId()
  const peliculaId = opcion.funcion?.pelicula.id ?? ('pelicula' in compra.funcion ? compra.funcion.pelicula.id : '')
  const { carga, reintentar } = useDatos(
    (senal) =>
      api.get('/api/v1/funciones', { consulta: { pelicula_id: peliculaId, limite: 200 }, senal }),
    [peliculaId],
  )
  const sugerida = opcion.funcion_sugerida
  const [eleccion, setEleccion] = useState<{ sede: string | null; dia: string | null; destino: string | null }>({
    sede: sugerida?.sede.id ?? null,
    dia: sugerida ? fechaLima(sugerida.inicia_en) : null,
    destino: null,
  })

  if (carga.estado === 'cargando') return <Esqueleto filas={2} etiqueta="Cargando las funciones" />
  if (carga.estado === 'error') return <ErrorConReintento error={carga.error} reintentar={reintentar} />
  const destinos = destinosDeCambio(carga.datos.items, opcion)
  const { sedes, sede, deSede, dias } = sedesYDias(destinos, opcion.funcion?.sede.id ?? null, eleccion.sede)
  const dia = eleccion.dia && dias.includes(eleccion.dia) ? eleccion.dia : (dias[0] ?? null)
  const horarios = deSede.filter((f) => fechaLima(f.inicia_en) === dia)
  const destino = horarios.find((f) => f.id === eleccion.destino) ?? null

  if (destinos.length === 0) {
    return (
      <div className="vacio">
        <h3>No hay otras funciones de esta película a la venta</h3>
        <p>Puedes pedir el reembolso, o volver más tarde: tienes hasta el {diaYHora(opcion.vence_en)}.</p>
        <button type="button" className="boton secundario" onClick={alVolver}>
          Volver a las opciones
        </button>
      </div>
    )
  }
  return (
    <div className="seccion">
      <h3 id={`${id}-titulo`}>Elige la función nueva</h3>
      <div className="campo">
        <label htmlFor={`${id}-sede`}>Sede</label>
        <select
          id={`${id}-sede`}
          value={sede?.id ?? ''}
          onChange={(e) => setEleccion({ sede: e.target.value, dia: null, destino: null })}
        >
          {sedes.map((s) => (
            <option key={s.id} value={s.id}>
              {s.nombre}
            </option>
          ))}
        </select>
      </div>
      <Desplazable role="group" aria-label="Día" className="chips">
        {dias.map((d) => (
          <button
            key={d}
            type="button"
            className="chip"
            aria-pressed={d === dia}
            onClick={() => setEleccion((x) => ({ ...x, sede: sede?.id ?? null, dia: d, destino: null }))}
          >
            {diaDeFecha(d)}
          </button>
        ))}
      </Desplazable>
      <div role="group" aria-label="Horario" className="horarios">
        {horarios.map((f) => (
          <button
            key={f.id}
            type="button"
            className="horario"
            aria-pressed={f.id === destino?.id}
            onClick={() => setEleccion({ sede: sede?.id ?? null, dia, destino: f.id })}
          >
            <strong>{hora(f.inicia_en)}</strong>
            <span>
              {f.formato} · {idioma(f.idioma)} · Sala {f.sala.numero}
            </span>
            {f.id === opcion.funcion_sugerida_id && <span>Sugerida</span>}
          </button>
        ))}
      </div>
      {destino ? (
        <ElegirAsientos key={destino.id} funcionId={destino.id} opcion={opcion} alVolver={alVolver} alCambiar={alCambiar} />
      ) : (
        <button type="button" className="boton secundario" onClick={alVolver}>
          Volver a las opciones
        </button>
      )}
    </div>
  )
}

function ElegirAsientos({
  funcionId,
  opcion,
  alVolver,
  alCambiar,
}: {
  funcionId: string
  opcion: OpcionCancelacion
  alVolver: () => void
  alCambiar: () => void
}) {
  const [estado, despachar] = useReducer(reducir, null)
  const [falla, setFalla] = useState<unknown>(null)
  const [vuelta, setVuelta] = useState(0)
  const [aviso, setAviso] = useState<string | null>(null)
  const accion = useAccion()
  const necesarios = opcion.entradas.length

  useEffect(() => {
    const control = new AbortController()
    api.get('/api/v1/funciones/{funcion_id}/mapa', { ruta: { funcion_id: funcionId }, senal: control.signal }).then(
      (mapa) => despachar({ tipo: 'instantanea', mapa, recibidoMs: Date.now() }),
      (e: unknown) => {
        if (!(e instanceof DOMException && e.name === 'AbortError')) setFalla(e)
      },
    )
    return () => control.abort()
  }, [funcionId, vuelta])

  if (falla) {
    return (
      <ErrorConReintento
        error={falla}
        reintentar={() => {
          setFalla(null)
          setVuelta((v) => v + 1)
        }}
      />
    )
  }
  if (!estado) return <Esqueleto filas={3} etiqueta="Cargando el mapa de asientos" />

  function alternar(asientoId: string) {
    if (!estado) return
    setAviso(null)
    const ya = estado.seleccion.includes(asientoId)
    // Con una sola entrada, tocar otro asiento cambia la elección; con más, no se pasa del total.
    if (!ya && estado.seleccion.length >= necesarios) {
      if (necesarios === 1) despachar({ tipo: 'elegir', ids: [asientoId] })
      return
    }
    despachar({ tipo: 'alternar', id: asientoId })
  }

  const elegidos = etiquetasDe(estado, estado.seleccion)
  const falta = errorDeCambio(estado.seleccion.length, necesarios)

  async function confirmar() {
    if (!estado || falta) return
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/opciones-cancelacion/{opcion_id}/eleccion', {
        ruta: { opcion_id: opcion.id },
        cuerpo: { eleccion: 'cambio', funcion_destino_id: funcionId, asiento_ids: estado.seleccion },
      }),
    )
    if (r.ok) {
      alCambiar()
      return
    }
    const e = r.error
    if (e instanceof ErrorApi && (e.codigo === 'ASIENTO_NO_DISPONIBLE' || e.codigo === 'ASIENTO_AISLADO')) {
      const perdidos = Array.isArray(e.datos.asiento_ids) ? (e.datos.asiento_ids as string[]) : []
      const aislados = Array.isArray(e.datos.asientos_aislados) ? (e.datos.asientos_aislados as string[]) : []
      despachar({ tipo: 'rechazo', perdidos, aislados: [] })
      setAviso(mensajeDeError(e, { asientos: e.codigo === 'ASIENTO_AISLADO' ? aislados : etiquetasDe(estado, perdidos) }))
      setVuelta((v) => v + 1)
    }
  }

  return (
    <section className="seccion" aria-labelledby="titulo-mapa-cambio">
      <div className="solo-lectores" aria-live="polite" aria-atomic="true">
        {estado.anuncio}
      </div>
      <h3 id="titulo-mapa-cambio">
        Elige {necesarios === 1 ? '1 asiento' : `${necesarios} asientos`} en la función nueva
      </h3>
      <p className="meta">Tus entradas mantienen su tipo y su precio: el cambio no tiene costo.</p>
      <Leyenda />
      <MapaAsientos estado={estado} alternar={alternar} descripcionMarcas={aviso ? 'aviso-cambio' : undefined} />
      {(aviso || accion.error !== null) && (
        <div id="aviso-cambio" className="alerta error" role="alert">
          <p>{aviso ?? mensajeDeError(accion.error, { accion: 'elegir' })}</p>
        </div>
      )}
      <p aria-live="polite">
        {elegidos.length > 0 ? `Elegiste ${lista.format(elegidos)}. ` : ''}
        {falta ?? 'Listo para confirmar.'}
      </p>
      <div className="acciones-reventa">
        <button type="button" className="boton secundario" onClick={alVolver} disabled={accion.ocupado}>
          Volver a las opciones
        </button>
        <button type="button" className="boton" onClick={() => void confirmar()} disabled={accion.ocupado || falta !== null}>
          {accion.ocupado
            ? 'Cambiando tus entradas…'
            : `Confirmar el cambio${elegidos.length > 0 ? ` a ${lista.format(elegidos)}` : ''}`}
        </button>
      </div>
    </section>
  )
}
