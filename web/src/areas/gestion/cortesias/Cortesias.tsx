// Cortesías (E12 §3; E07 §14; RF-GER-09; RN-20, RN-47; CB-64). Sede, día y función como en la
// ficha del cliente; asientos en el mapa (duda 299); motivo y, si se quiere, el correo de quien la
// recibe (solo se envía, no se guarda en el navegador). Emitir pide confirmación. Si la operación
// pasa el umbral de masiva, queda pendiente de aprobación con los asientos reservados.
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { Cortesia, FuncionResumen } from '../../../api/tipos'
import { Qr } from '../../cliente/entradas/Qr'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, fechaLima, hora, proximosDias } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { ESTADO_CORTESIA, textoEstado } from '../comun/logica'
import { useMapaGestion } from '../comun/mapa'
import { MapaGestion } from '../comun/MapaGestion'
import { entradasConQr, quedoPendiente, validarCortesia } from './logica'
import { Desplazable } from '../../../componentes/Desplazable'

export default function Cortesias() {
  const { cuenta } = useSesion()
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const [sedeElegida, setSedeElegida] = useState('')
  const sedeId = cuenta?.sede_id ?? sedeElegida
  const [dia, setDia] = useState(() => fechaLima(new Date()))
  const [funcion, setFuncion] = useState<FuncionResumen | null>(null)
  const dias = proximosDias(new Date(), 7)
  const listaSedes = sedes.carga.estado === 'listo' ? sedes.carga.datos.items : []

  const funciones = useDatos(
    async (senal) =>
      sedeId ? (await api.get('/api/v1/funciones', { consulta: { sede_id: sedeId, fecha: dia, limite: 200 }, senal })).items : [],
    [sedeId, dia],
  )

  return (
    <>
      <Titulo texto="Cortesías">Cortesías</Titulo>
      <p className="meta">
        Entradas sin costo con motivo, dentro del cupo de cada función. Muchas en una sola operación necesitan la
        aprobación de otra persona: mientras tanto, sus asientos quedan reservados.
      </p>
      <section className="bloque-gestion" aria-labelledby="titulo-elegir-funcion">
        <h2 id="titulo-elegir-funcion">Función</h2>
        {!cuenta?.sede_id && (
          <div className="campo">
            <label htmlFor="cortesia-sede">Sede</label>
            <select
              id="cortesia-sede"
              value={sedeElegida}
              onChange={(e) => {
                setSedeElegida(e.target.value)
                setFuncion(null)
              }}
            >
              <option value="">Elige una sede</option>
              {listaSedes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.nombre}
                </option>
              ))}
            </select>
          </div>
        )}
        <Desplazable className="chips" role="group" aria-label="Día">
          {dias.map((d) => (
            <button
              key={d}
              type="button"
              className="chip"
              aria-pressed={d === dia}
              onClick={() => {
                setDia(d)
                setFuncion(null)
              }}
            >
              {diaDeFecha(d)}
            </button>
          ))}
        </Desplazable>
        {!sedeId && <p className="meta">Elige una sede.</p>}
        {sedeId && funciones.carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando las funciones" />}
        {funciones.carga.estado === 'error' && <ErrorConReintento error={funciones.carga.error} reintentar={funciones.reintentar} />}
        {sedeId && funciones.carga.estado === 'listo' &&
          (funciones.carga.datos.length === 0 ? (
            <p className="meta">No hay funciones en venta ese día. Elige otro día.</p>
          ) : (
            <div className="horarios" role="group" aria-label="Funciones">
              {funciones.carga.datos.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  className="horario"
                  aria-pressed={funcion?.id === f.id}
                  onClick={() => setFuncion(f)}
                >
                  <strong>{hora(f.inicia_en)}</strong>
                  <span>
                    {f.pelicula.titulo} · Sala {f.sala.numero} · {f.formato}
                  </span>
                </button>
              ))}
            </div>
          ))}
      </section>
      {funcion && <CortesiasDeFuncion key={funcion.id} funcion={funcion} />}
    </>
  )
}

function CortesiasDeFuncion({ funcion }: { funcion: FuncionResumen }) {
  const [vuelta, setVuelta] = useState(0)
  const m = useMapaGestion(funcion.id, vuelta)
  const lista = useDatos(
    (senal) => api.get('/api/v1/admin/cortesias', { consulta: { funcion_id: funcion.id }, senal }),
    [funcion.id, vuelta],
  )
  const [motivo, setMotivo] = useState('')
  const [correo, setCorreo] = useState('')
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [confirmando, setConfirmando] = useState(false)
  const [resultado, setResultado] = useState<{ texto: string; cortesia: Cortesia | null } | null>(null)
  const [verQr, setVerQr] = useState<string | null>(null)
  const accion = useAccion()
  const seleccion = m.estado?.seleccion ?? []
  const etiquetas = seleccion.map((id) => m.estado?.porId.get(id)?.etiqueta ?? '')

  function pedir() {
    const e = validarCortesia(motivo, correo, seleccion.length)
    setErrores(e)
    if (Object.keys(e).length) return
    accion.limpiar()
    setResultado(null)
    setConfirmando(true)
  }

  async function emitir() {
    setConfirmando(false)
    const ids = [...seleccion]
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/cortesias', {
        cuerpo: {
          motivo: motivo.trim(),
          ...(correo.trim() ? { destinatario_correo: correo.trim() } : {}),
          items: [{ funcion_id: funcion.id, asiento_ids: ids }],
        },
      }),
    )
    if (r.ok) {
      if (quedoPendiente(r.valor)) {
        setResultado({
          texto: `Son muchas cortesías en una operación: quedaron pendientes de aprobación y sus ${ids.length} asientos, reservados. Las verás emitidas cuando otra persona las apruebe.`,
          cortesia: null,
        })
      } else {
        setResultado({
          texto: `Emitimos ${r.valor.cantidad} ${r.valor.cantidad === 1 ? 'cortesía' : 'cortesías'}${
            r.valor.destinatario_correo ? ': se enviarán por correo' : ': muéstralas o imprímelas'
          }.`,
          cortesia: r.valor,
        })
        setVerQr(r.valor.id)
      }
      setMotivo('')
      setCorreo('')
    }
    m.limpiar()
    setVuelta((v) => v + 1)
  }

  return (
    <>
      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Emitiendo…</p>}
        {resultado && <p className="alerta info">{resultado.texto}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'cortesia' })}
        </p>
      )}
      <div className="dos-columnas-gestion">
        <section className="bloque-gestion" aria-labelledby="titulo-mapa-cortesia">
          <h2 id="titulo-mapa-cortesia">
            {funcion.pelicula.titulo} · {diaYHora(funcion.inicia_en)}
          </h2>
          <MapaGestion carga={m.carga} reintentar={m.reintentar} estado={m.estado} alAlternar={m.alternar} />
          {errores.asientos && <p className="error-campo">{errores.asientos}</p>}
        </section>
        <section className="bloque-gestion" aria-labelledby="titulo-emitir">
          <h2 id="titulo-emitir">Emitir</h2>
          <Campo id="cortesia-motivo" etiqueta="Motivo" valor={motivo} maximo={500} error={errores.motivo} alCambiar={setMotivo} />
          <Campo
            id="cortesia-correo"
            etiqueta="Correo de quien la recibe (opcional)"
            tipo="email"
            modo="email"
            valor={correo}
            maximo={254}
            error={errores.destinatario_correo}
            ayuda="Sin correo, las entradas se muestran aquí para imprimirlas."
            alCambiar={setCorreo}
          />
          <button type="button" className="boton" onClick={pedir} disabled={accion.ocupado}>
            {seleccion.length === 0
              ? 'Emitir cortesías'
              : `Emitir ${seleccion.length} ${seleccion.length === 1 ? 'cortesía' : 'cortesías'}`}
          </button>
        </section>
      </div>

      <section className="bloque-gestion" aria-labelledby="titulo-cortesias-funcion">
        <h2 id="titulo-cortesias-funcion">Cortesías de esta función</h2>
        {lista.carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando las cortesías" />}
        {lista.carga.estado === 'error' && <ErrorConReintento error={lista.carga.error} reintentar={lista.reintentar} />}
        {lista.carga.estado === 'listo' &&
          (lista.carga.datos.items.length === 0 ? (
            <Vacio titulo="Esta función aún no tiene cortesías">
              <p>Elige asientos libres en el mapa y escribe el motivo.</p>
            </Vacio>
          ) : (
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de cortesías">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Motivo</th>
                    <th scope="col">Entradas</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Pedida</th>
                    <th scope="col">QR</th>
                  </tr>
                </thead>
                <tbody>
                  {lista.carga.datos.items.map((c) => (
                    <tr key={c.id}>
                      <th scope="row">{c.motivo}</th>
                      <td className="cifra-gestion">{c.cantidad}</td>
                      <td>
                        <span className="estado-gestion">{textoEstado(ESTADO_CORTESIA, c.estado)}</span>
                      </td>
                      <td className="cifra-gestion">{diaYHora(c.creado_en)}</td>
                      <td>
                        {entradasConQr(c).length > 0 ? (
                          <button
                            type="button"
                            className="boton secundario"
                            aria-expanded={verQr === c.id}
                            onClick={() => setVerQr(verQr === c.id ? null : c.id)}
                          >
                            {verQr === c.id ? 'Ocultar entradas' : 'Ver entradas'}
                          </button>
                        ) : (
                          <span className="meta">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        {lista.carga.estado === 'listo' &&
          lista.carga.datos.items
            .filter((c) => c.id === verQr)
            .map((c) => (
              <div key={c.id} className="rejilla-gestion">
                {entradasConQr(c).map((e) => (
                  <figure key={e.id} className="bloque-gestion">
                    <Qr texto={e.token_qr!} etiqueta={`Código QR de la cortesía, asiento ${e.asiento_etiqueta}`} />
                    <figcaption>
                      Asiento {e.asiento_etiqueta} · {funcion.pelicula.titulo} · {diaYHora(funcion.inicia_en)}
                    </figcaption>
                  </figure>
                ))}
              </div>
            ))}
      </section>

      <Confirmar
        abierto={confirmando}
        titulo={`Emitir ${seleccion.length} ${seleccion.length === 1 ? 'cortesía' : 'cortesías'}`}
        textoConfirmar="Emitir"
        textoVolver="Volver"
        alCerrar={() => setConfirmando(false)}
        alConfirmar={() => void emitir()}
      >
        <p>
          {funcion.pelicula.titulo} · {diaYHora(funcion.inicia_en)} · Sala {funcion.sala.numero}
        </p>
        <p>Asientos: {etiquetas.join(', ')}.</p>
        <p>
          {correo.trim() ? 'Se enviarán por correo a la dirección que escribiste.' : 'Las verás aquí para imprimirlas.'} Una
          cortesía no se puede revender.
        </p>
      </Confirmar>
    </>
  )
}
