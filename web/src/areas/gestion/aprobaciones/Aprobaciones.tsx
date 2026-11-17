// Aprobaciones (E12 §3; E07 §13; E10 §5; RF-GER-08, 09; CB-63). Lista las solicitudes pendientes
// (o todas) con lo que pidió cada una. Quien la pidió la ve, pero sin "Aprobar" ni "Rechazar". Toda
// resolución pide confirmación; el resultado se muestra solo con la respuesta del servidor.
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { SolicitudAprobacion } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto } from '../comun/Campo'
import { ESTADO_SOLICITUD, textoEstado } from '../comun/logica'
import { describir, esPropia, puedeResolver, textoResuelta } from './logica'

type Filtro = 'pendiente' | 'todas'
type Pendiente = { solicitud: SolicitudAprobacion; decision: 'aprobar' | 'rechazar' } | null

export default function Aprobaciones() {
  const { cuenta } = useSesion()
  const [filtro, setFiltro] = useState<Filtro>('pendiente')
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [solicitudes, sedes] = await Promise.all([
        api.get('/api/v1/admin/aprobaciones', { consulta: filtro === 'pendiente' ? { estado: 'pendiente' } : {}, senal }),
        api.get('/api/v1/sedes', { senal }),
      ])
      return { solicitudes: solicitudes.items, sedes: new Map(sedes.items.map((s) => [s.id, s.nombre])) }
    },
    [filtro, vuelta],
  )
  const [pendiente, setPendiente] = useState<Pendiente>(null)
  const [comentario, setComentario] = useState('')
  const [errorComentario, setErrorComentario] = useState<string | null>(null)
  const [resultado, setResultado] = useState<string | null>(null)
  const accion = useAccion()

  const nombreSede = (id: string) => (carga.estado === 'listo' ? carga.datos.sedes.get(id) : undefined)

  function abrir(solicitud: SolicitudAprobacion, decision: 'aprobar' | 'rechazar') {
    accion.limpiar()
    setResultado(null)
    setComentario('')
    setErrorComentario(null)
    setPendiente({ solicitud, decision })
  }

  async function resolver() {
    if (!pendiente) return
    const { solicitud, decision } = pendiente
    const texto = comentario.trim()
    if (decision === 'rechazar' && !texto) {
      setErrorComentario('Escribe por qué la rechazas: lo verá quien la pidió.')
      return
    }
    // Se cierra antes de la respuesta: lo que se ve mientras tanto no parece un resultado.
    setPendiente(null)
    const r = await accion.ejecutar(() =>
      decision === 'aprobar'
        ? api.post('/api/v1/admin/aprobaciones/{solicitud_id}/aprobacion', {
            ruta: { solicitud_id: solicitud.id },
            cuerpo: texto ? { comentario: texto } : {},
          })
        : api.post('/api/v1/admin/aprobaciones/{solicitud_id}/rechazo', {
            ruta: { solicitud_id: solicitud.id },
            cuerpo: { comentario: texto },
          }),
    )
    if (r.ok) {
      setResultado(textoResuelta(r.valor, describir(r.valor, nombreSede)))
      setVuelta((v) => v + 1)
    }
  }

  const desc = pendiente ? describir(pendiente.solicitud, nombreSede) : null

  return (
    <>
      <Titulo texto="Aprobaciones">Aprobaciones</Titulo>
      <p className="meta">
        Un cambio grande de precios o una cortesía masiva necesitan que otra persona con permiso de aprobar los revise.
        Quien pidió una solicitud no puede resolverla.
      </p>
      <div className="chips envuelve" role="group" aria-label="Qué solicitudes ver">
        <button type="button" className="chip" aria-pressed={filtro === 'pendiente'} onClick={() => setFiltro('pendiente')}>
          Pendientes
        </button>
        <button type="button" className="chip" aria-pressed={filtro === 'todas'} onClick={() => setFiltro('todas')}>
          Todas
        </button>
      </div>

      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Enviando tu decisión…</p>}
        {resultado && <p className="alerta info">{resultado}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'resolver' })}
        </p>
      )}

      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las solicitudes" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.solicitudes.length === 0 ? (
          <Vacio titulo={filtro === 'pendiente' ? 'No hay solicitudes pendientes' : 'Todavía no hay solicitudes'}>
            <p>
              Cuando alguien publique un cambio grande de precios o pida cortesías masivas, aparecerá aquí.
              {filtro === 'pendiente' && ' Para ver las ya resueltas, elige "Todas".'}
            </p>
          </Vacio>
        ) : (
          <section className="bloque-gestion" aria-labelledby="titulo-solicitudes">
            <h2 id="titulo-solicitudes">{filtro === 'pendiente' ? 'Por resolver' : 'Solicitudes'}</h2>
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-labelledby="titulo-solicitudes">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Solicitud</th>
                    <th scope="col">Pedida</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Decisión</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.solicitudes.map((s) => {
                    const d = describir(s, nombreSede)
                    const propia = esPropia(s, cuenta?.id)
                    return (
                      <tr key={s.id}>
                        <th scope="row">
                          {d.titulo}
                          {d.detalle.length > 0 && (
                            <ul className="meta">
                              {d.detalle.map((linea, i) => (
                                <li key={i}>{linea}</li>
                              ))}
                            </ul>
                          )}
                        </th>
                        <td className="cifra-gestion">
                          {diaYHora(s.creado_en)}
                          <br />
                          <span className="meta">{propia ? 'por ti' : 'por otra persona'}</span>
                        </td>
                        <td>
                          <span className="estado-gestion">{textoEstado(ESTADO_SOLICITUD, s.estado)}</span>
                          {s.comentario && <p className="meta">“{s.comentario}”</p>}
                        </td>
                        <td className="acciones-celda-gestion">
                          {puedeResolver(s, cuenta?.id) ? (
                            <div className="acciones-gestion">
                              <button type="button" className="boton" disabled={accion.ocupado} onClick={() => abrir(s, 'aprobar')}>
                                Aprobar
                              </button>
                              <button
                                type="button"
                                className="boton peligro"
                                disabled={accion.ocupado}
                                onClick={() => abrir(s, 'rechazar')}
                              >
                                Rechazar
                              </button>
                            </div>
                          ) : s.estado === 'pendiente' && propia ? (
                            <span className="meta">La pediste tú: debe resolverla otra persona.</span>
                          ) : (
                            <span className="meta">{s.resuelta_en ? `Resuelta ${diaYHora(s.resuelta_en)}` : '—'}</span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        ))}

      <Confirmar
        abierto={pendiente !== null}
        titulo={
          pendiente && desc
            ? `${pendiente.decision === 'aprobar' ? 'Aprobar' : 'Rechazar'}: ${desc.titulo.toLowerCase()}`
            : 'Resolver la solicitud'
        }
        textoConfirmar={pendiente?.decision === 'rechazar' ? 'Rechazar' : 'Aprobar'}
        textoVolver="Volver"
        peligro={pendiente?.decision === 'rechazar'}
        alCerrar={() => setPendiente(null)}
        alConfirmar={() => void resolver()}
      >
        {pendiente && desc && (
          <>
            <p>{pendiente.decision === 'aprobar' ? desc.alAprobar : desc.alRechazar}</p>
            <AreaTexto
              id="comentario-resolucion"
              etiqueta={pendiente.decision === 'rechazar' ? 'Motivo del rechazo' : 'Comentario (opcional)'}
              valor={comentario}
              maximo={1000}
              error={errorComentario ?? undefined}
              alCambiar={(v) => {
                setComentario(v)
                setErrorComentario(null)
              }}
            />
          </>
        )}
      </Confirmar>
    </>
  )
}
