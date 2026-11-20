// Reclamos (E12 §3; RNF-LEG-03; E07 §10; dudas 322 y 97). Lista los reclamos de la sede
// (supervisor) o de todas (finanzas) con el plazo visible; el detalle permite atenderlo y
// responderlo. Responder exige `en_atencion` (E05): si sigue `registrado`, al enviar la respuesta
// primero se atiende. Todo resultado se muestra con la respuesta del servidor.
// Los datos del reclamante se ven en pantalla porque hacen falta para atender; nunca se registran.
import { useState, type FormEvent } from 'react'

import { api } from '../../../api/cliente'
import type { ReclamoCompleto } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora, soles } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto } from '../comun/Campo'
import {
  DOC_TIPO,
  ESTADO_RECLAMO_GESTION,
  filtrarReclamos,
  plazoDe,
  revisarRespuesta,
  type FiltroReclamos,
} from './logica'

export default function Reclamos() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [reclamos, sedes] = await Promise.all([
        api.get('/api/v1/admin/reclamos', { senal }),
        api.get('/api/v1/sedes', { senal }),
      ])
      return { reclamos: reclamos.items, sedes: new Map(sedes.items.map((s) => [s.id, s.nombre])) }
    },
    [vuelta],
  )
  const [filtro, setFiltro] = useState<FiltroReclamos>('pendientes')
  const [elegido, setElegido] = useState<ReclamoCompleto | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)

  function alCambiar(r: ReclamoCompleto, mensaje: string) {
    setElegido(r)
    setHecho(mensaje)
    setVuelta((v) => v + 1)
  }

  const sede = (id: string) => (carga.estado === 'listo' ? (carga.datos.sedes.get(id) ?? 'Sede') : 'Sede')

  return (
    <>
      <Titulo texto="Reclamos">Reclamos</Titulo>
      <p className="meta">
        Libro de Reclamaciones. La respuesta llega por correo a quien reclamó y debe enviarse dentro del plazo legal de 15
        días hábiles.
      </p>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>

      {elegido ? (
        <Detalle
          key={elegido.id}
          reclamo={elegido}
          nombreSede={sede(elegido.sede_id)}
          alCambiar={alCambiar}
          alVolver={() => {
            setElegido(null)
            setHecho(null)
          }}
        />
      ) : (
        <>
          <div className="chips envuelve" role="group" aria-label="Qué reclamos ver">
            {(
              [
                ['pendientes', 'Sin responder'],
                ['respondidos', 'Respondidos'],
                ['todos', 'Todos'],
              ] as const
            ).map(([valor, texto]) => (
              <button key={valor} type="button" className="chip" aria-pressed={filtro === valor} onClick={() => setFiltro(valor)}>
                {texto}
              </button>
            ))}
          </div>
          {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando los reclamos" />}
          {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
          {carga.estado === 'listo' && (
            <Lista
              reclamos={filtrarReclamos(carga.datos.reclamos, filtro)}
              filtro={filtro}
              sede={sede}
              alVer={(r) => {
                setHecho(null)
                setElegido(r)
              }}
            />
          )}
        </>
      )}
    </>
  )
}

function Lista({
  reclamos,
  filtro,
  sede,
  alVer,
}: {
  reclamos: ReclamoCompleto[]
  filtro: FiltroReclamos
  sede: (id: string) => string
  alVer: (r: ReclamoCompleto) => void
}) {
  if (reclamos.length === 0) {
    return (
      <Vacio titulo={filtro === 'pendientes' ? 'No hay reclamos sin responder' : 'No hay reclamos'}>
        <p>
          Cuando alguien presente un reclamo o una queja, aparecerá aquí con su plazo.
          {filtro !== 'todos' && ' Para ver todos, elige "Todos".'}
        </p>
      </Vacio>
    )
  }
  const ahora = new Date()
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-lista-reclamos">
      <h2 id="titulo-lista-reclamos">{filtro === 'pendientes' ? 'Por responder, del más urgente' : 'Reclamos'}</h2>
      <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de reclamos">
        <table className="tabla-gestion">
          <thead>
            <tr>
              <th scope="col">Número</th>
              <th scope="col">Tipo</th>
              <th scope="col">Sede</th>
              <th scope="col">Presentado</th>
              <th scope="col">Plazo</th>
              <th scope="col">Estado</th>
              <th scope="col">
                <span className="solo-lectores">Acciones</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {reclamos.map((r) => {
              const plazo = plazoDe(r, ahora)
              return (
                <tr key={r.id}>
                  <th scope="row" className="cifra-gestion">
                    {r.numero}
                  </th>
                  <td>{r.tipo === 'queja' ? 'Queja' : 'Reclamo'}</td>
                  <td>{sede(r.sede_id)}</td>
                  <td className="cifra-gestion">{diaYHora(r.registrado_en)}</td>
                  <td>
                    <span className={plazo.urge ? 'estado-gestion atencion-gestion' : 'cifra-gestion'}>{plazo.texto}</span>
                    {r.estado !== 'respondido' && <span className="meta"> · {diaYHora(r.vence_en)}</span>}
                  </td>
                  <td>
                    <span className="estado-gestion">{ESTADO_RECLAMO_GESTION[r.estado] ?? r.estado}</span>
                  </td>
                  <td className="acciones-celda-gestion">
                    <button type="button" className="boton secundario" aria-label={`Ver ${r.numero}`} onClick={() => alVer(r)}>
                      Ver
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Detalle({
  reclamo,
  nombreSede,
  alCambiar,
  alVolver,
}: {
  reclamo: ReclamoCompleto
  nombreSede: string
  alCambiar: (r: ReclamoCompleto, mensaje: string) => void
  alVolver: () => void
}) {
  const [respuesta, setRespuesta] = useState('')
  const [errorRespuesta, setErrorRespuesta] = useState<string | null>(null)
  const accion = useAccion()
  const plazo = plazoDe(reclamo, new Date())

  async function atender() {
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/reclamos/{reclamo_id}/atencion', { ruta: { reclamo_id: reclamo.id } }),
    )
    if (r.ok) alCambiar(r.valor, `${reclamo.numero} quedó en atención. Ahora puedes responderlo.`)
  }

  async function responder(e: FormEvent) {
    e.preventDefault()
    const error = revisarRespuesta(respuesta)
    setErrorRespuesta(error)
    if (error) return
    const r = await accion.ejecutar(async () => {
      if (reclamo.estado === 'registrado') {
        await api.post('/api/v1/admin/reclamos/{reclamo_id}/atencion', { ruta: { reclamo_id: reclamo.id } })
      }
      return api.post('/api/v1/admin/reclamos/{reclamo_id}/respuesta', {
        ruta: { reclamo_id: reclamo.id },
        cuerpo: { respuesta: respuesta.trim() },
      })
    })
    if (r.ok) alCambiar(r.valor, `Respondiste ${reclamo.numero}. La respuesta se envió por correo a quien reclamó.`)
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-reclamo">
      <h2 id="titulo-reclamo">
        {reclamo.tipo === 'queja' ? 'Queja' : 'Reclamo'} {reclamo.numero}
      </h2>
      <div className="acciones-gestion">
        <span className="estado-gestion">{ESTADO_RECLAMO_GESTION[reclamo.estado] ?? reclamo.estado}</span>
        <span className={plazo.urge ? 'estado-gestion atencion-gestion' : 'meta'}>
          {plazo.texto} · {diaYHora(reclamo.estado === 'respondido' && reclamo.respondido_en ? reclamo.respondido_en : reclamo.vence_en)}
        </span>
      </div>
      <dl className="resumen-gestion">
        <div>
          <dt>Sede</dt>
          <dd>{nombreSede}</dd>
        </div>
        <div>
          <dt>Presentado</dt>
          <dd>{diaYHora(reclamo.registrado_en)}</dd>
        </div>
        <div>
          <dt>Nombre</dt>
          <dd>{reclamo.nombre}</dd>
        </div>
        <div>
          <dt>Documento</dt>
          <dd>
            {DOC_TIPO[reclamo.doc_tipo] ?? reclamo.doc_tipo} {reclamo.doc_numero}
          </dd>
        </div>
        <div>
          <dt>Correo</dt>
          <dd className="texto-largo-gestion">{reclamo.correo}</dd>
        </div>
        <div>
          <dt>Teléfono</dt>
          <dd>{reclamo.telefono ?? 'No lo dio'}</dd>
        </div>
        <div>
          <dt>Domicilio</dt>
          <dd className="texto-largo-gestion">{reclamo.domicilio}</dd>
        </div>
        {reclamo.es_menor && (
          <div>
            <dt>Menor de edad; lo presenta</dt>
            <dd>{reclamo.apoderado_nombre}</dd>
          </div>
        )}
        <div>
          <dt>Sobre</dt>
          <dd>{reclamo.bien_tipo === 'producto' ? 'Un producto' : 'Un servicio'}</dd>
        </div>
        <div>
          <dt>Monto reclamado</dt>
          <dd>{reclamo.monto_reclamado ? soles(reclamo.monto_reclamado) : 'No indicó'}</dd>
        </div>
        <div>
          <dt>Compra</dt>
          <dd>{reclamo.codigo_compra ?? 'No indicó'}</dd>
        </div>
      </dl>
      <div className="texto-reclamo-gestion">
        <h3>Detalle de lo ocurrido</h3>
        <p>{reclamo.descripcion}</p>
        <h3>Pedido del consumidor</h3>
        <p>{reclamo.pedido}</p>
        {reclamo.respuesta && (
          <>
            <h3>Respuesta enviada</h3>
            <p>{reclamo.respuesta}</p>
          </>
        )}
      </div>

      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}

      {reclamo.estado === 'registrado' && (
        <div className="acciones-gestion">
          <button type="button" className="boton secundario" disabled={accion.ocupado} onClick={() => void atender()}>
            Atender este reclamo
          </button>
          <span className="meta">Avisa que alguien ya lo está viendo.</span>
        </div>
      )}

      {reclamo.estado !== 'respondido' && (
        <form className="formulario-gestion" noValidate onSubmit={(e) => void responder(e)}>
          <AreaTexto
            id="respuesta-reclamo"
            etiqueta="Respuesta"
            valor={respuesta}
            alCambiar={setRespuesta}
            error={errorRespuesta ?? undefined}
            ayuda="Al menos 20 caracteres. Se envía por correo y queda en el seguimiento del reclamo."
            maximo={4000}
          />
          <div className="acciones-gestion">
            <button type="submit" className="boton" disabled={accion.ocupado}>
              {accion.ocupado ? 'Enviando…' : 'Enviar respuesta'}
            </button>
          </div>
        </form>
      )}
      <div>
        <button type="button" className="boton-enlace" onClick={alVolver}>
          Volver a la lista
        </button>
      </div>
    </section>
  )
}
