// Preventas (E12 §3; E07 §5; RF-GER-10; RNF-ESP-02; CB-38). Lista, alta y cambio (solo mientras
// está programada), ritmo de admisión (rige en ≤ 2 s sin detener nada) y cierre. Las funciones se
// eligen por sede y día entre las `programada` de la película (`GET /admin/funciones`, duda 298).
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { FuncionAdmin, Pelicula, PreventaAdmin, Sede } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora, fechaLima, hora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { Campo } from '../comun/Campo'
import { aLocalLima, ESTADO_PREVENTA, normalizarEntero, textoEstado } from '../comun/logica'
import { accionesPreventa, armarPreventa, type FormPreventa } from './logica'

type Edicion = { tipo: 'nueva' } | { tipo: 'cambio'; preventa: PreventaAdmin } | null
type PorConfirmar = { tipo: 'cerrar'; p: PreventaAdmin } | { tipo: 'ritmo'; p: PreventaAdmin; ritmo: number } | null

export default function Preventas() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [preventas, peliculas, sedes] = await Promise.all([
        api.get('/api/v1/admin/preventas', { senal }),
        api.get('/api/v1/peliculas', { senal }),
        api.get('/api/v1/sedes', { senal }),
      ])
      return { preventas: preventas.items, peliculas: peliculas.items, sedes: sedes.items }
    },
    [vuelta],
  )
  const [edicion, setEdicion] = useState<Edicion>(null)
  const [ritmos, setRitmos] = useState<Record<string, string>>({})
  const [errorRitmo, setErrorRitmo] = useState<Record<string, string>>({})
  const [porConfirmar, setPorConfirmar] = useState<PorConfirmar>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const accion = useAccion()

  const titulos = new Map(carga.estado === 'listo' ? carga.datos.peliculas.map((p) => [p.id, p.titulo]) : [])

  function pedirRitmo(p: PreventaAdmin) {
    const ritmo = normalizarEntero(ritmos[p.id] ?? '', 1, 5000)
    if (ritmo === null) {
      setErrorRitmo((e) => ({ ...e, [p.id]: 'Un número entero de 1 a 5000.' }))
      return
    }
    setErrorRitmo((e) => ({ ...e, [p.id]: '' }))
    accion.limpiar()
    setHecho(null)
    setPorConfirmar({ tipo: 'ritmo', p, ritmo })
  }

  async function confirmar() {
    const c = porConfirmar
    if (!c) return
    setPorConfirmar(null)
    const r = await accion.ejecutar(() =>
      c.tipo === 'cerrar'
        ? api.post('/api/v1/admin/preventas/{preventa_id}/cierre', { ruta: { preventa_id: c.p.id } })
        : api.put('/api/v1/admin/preventas/{preventa_id}/ritmo', {
            ruta: { preventa_id: c.p.id },
            cuerpo: { ritmo_admision_por_min: c.ritmo },
          }),
    )
    if (r.ok) {
      setHecho(
        c.tipo === 'cerrar'
          ? `Cerramos la preventa «${r.valor.nombre}».`
          : `El ritmo de «${r.valor.nombre}» ahora es ${r.valor.ritmo_admision_por_min} por minuto.`,
      )
      setRitmos((x) => ({ ...x, [c.p.id]: '' }))
      setVuelta((v) => v + 1)
    }
  }

  return (
    <>
      <Titulo texto="Preventas">Preventas</Titulo>
      <p className="meta">
        Una preventa abre una fila virtual para las funciones de un estreno: a la hora de apertura se admite gente al ritmo
        que indiques, con un límite de asientos por compra y por cuenta.
      </p>
      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Guardando…</p>}
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'preventa' })}
        </p>
      )}
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las preventas" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <section className="bloque-gestion" aria-labelledby="titulo-preventas">
          <h2 id="titulo-preventas">Preventas</h2>
          {carga.datos.preventas.length === 0 ? (
            <Vacio titulo="No hay preventas">
              <p>Crea una con "Nueva preventa" para el próximo estreno.</p>
            </Vacio>
          ) : (
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de preventas">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Preventa</th>
                    <th scope="col">Abre</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Límites</th>
                    <th scope="col">Ritmo por minuto</th>
                    <th scope="col">Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.preventas.map((p) => {
                    const a = accionesPreventa(p.estado)
                    return (
                      <tr key={p.id}>
                        <th scope="row">
                          {p.nombre}
                          <br />
                          <span className="meta">
                            {titulos.get(p.pelicula_id) ?? 'Película'} · {p.funcion_ids.length}{' '}
                            {p.funcion_ids.length === 1 ? 'función' : 'funciones'}
                          </span>
                        </th>
                        <td className="cifra-gestion">{diaYHora(p.inicia_en)}</td>
                        <td>
                          <span className="estado-gestion">{textoEstado(ESTADO_PREVENTA, p.estado)}</span>
                        </td>
                        <td className="cifra-gestion">
                          {p.max_asientos_por_compra} por compra
                          <br />
                          {p.max_asientos_por_cuenta} por cuenta
                        </td>
                        <td>
                          <span className="cifra-gestion">{p.ritmo_admision_por_min}</span>
                          {a.ritmo && (
                            <div className="acciones-gestion">
                              <Campo
                                id={`ritmo-${p.id}`}
                                etiqueta={`Nuevo ritmo, ${p.nombre}`}
                                oculta
                                enTabla
                                modo="numeric"
                                valor={ritmos[p.id] ?? ''}
                                error={errorRitmo[p.id] || undefined}
                                alCambiar={(v) => setRitmos((x) => ({ ...x, [p.id]: v }))}
                              />
                              <button
                                type="button"
                                className="boton secundario"
                                aria-label={`Cambiar ritmo, ${p.nombre}`}
                                disabled={accion.ocupado || !(ritmos[p.id] ?? '').trim()}
                                onClick={() => pedirRitmo(p)}
                              >
                                Cambiar ritmo
                              </button>
                            </div>
                          )}
                        </td>
                        <td className="acciones-celda-gestion">
                          <div className="acciones-gestion">
                            {a.editar && (
                              <button
                                type="button"
                                className="boton secundario"
                                aria-label={`Editar, ${p.nombre}`}
                                onClick={() => {
                                  setHecho(null)
                                  setEdicion({ tipo: 'cambio', preventa: p })
                                }}
                              >
                                Editar
                              </button>
                            )}
                            {a.cerrar && (
                              <button
                                type="button"
                                className="boton peligro"
                                aria-label={`Cerrar, ${p.nombre}`}
                                disabled={accion.ocupado}
                                onClick={() => {
                                  accion.limpiar()
                                  setHecho(null)
                                  setPorConfirmar({ tipo: 'cerrar', p })
                                }}
                              >
                                Cerrar
                              </button>
                            )}
                            {!a.editar && !a.cerrar && <span className="meta">—</span>}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          <div className="acciones-gestion">
            <button
              type="button"
              className="boton secundario"
              onClick={() => {
                setHecho(null)
                setEdicion({ tipo: 'nueva' })
              }}
            >
              Nueva preventa
            </button>
          </div>
        </section>
      )}
      {edicion && carga.estado === 'listo' && (
        <FormularioPreventa
          key={edicion.tipo === 'nueva' ? 'nueva' : edicion.preventa.id}
          edicion={edicion}
          peliculas={carga.datos.peliculas}
          sedes={carga.datos.sedes}
          alTerminar={(texto) => {
            setEdicion(null)
            setHecho(texto)
            setVuelta((v) => v + 1)
          }}
          alCancelar={() => setEdicion(null)}
        />
      )}
      <Confirmar
        abierto={porConfirmar !== null}
        titulo={
          porConfirmar?.tipo === 'cerrar'
            ? `Cerrar «${porConfirmar.p.nombre}»`
            : porConfirmar
              ? `Cambiar el ritmo de «${porConfirmar.p.nombre}»`
              : 'Preventa'
        }
        textoConfirmar={porConfirmar?.tipo === 'cerrar' ? 'Cerrar la preventa' : 'Cambiar el ritmo'}
        textoVolver="Volver"
        peligro={porConfirmar?.tipo === 'cerrar'}
        alCerrar={() => setPorConfirmar(null)}
        alConfirmar={() => void confirmar()}
      >
        {porConfirmar?.tipo === 'cerrar' && (
          <p>
            La fila deja de admitir gente y no se puede volver a abrir. Quien ya tiene asientos apartados puede terminar su
            compra.
          </p>
        )}
        {porConfirmar?.tipo === 'ritmo' && (
          <p>
            De {porConfirmar.p.ritmo_admision_por_min} a <strong>{porConfirmar.ritmo}</strong> personas por minuto. Rige en
            unos segundos, sin detener la fila.
          </p>
        )}
      </Confirmar>
    </>
  )
}

function FormularioPreventa({
  edicion,
  peliculas,
  sedes,
  alTerminar,
  alCancelar,
}: {
  edicion: NonNullable<Edicion>
  peliculas: Pelicula[]
  sedes: Sede[]
  alTerminar: (texto: string) => void
  alCancelar: () => void
}) {
  const actual = edicion.tipo === 'cambio' ? edicion.preventa : null
  const [form, setForm] = useState<FormPreventa>(() => ({
    pelicula_id: actual?.pelicula_id ?? '',
    nombre: actual?.nombre ?? '',
    inicia_en: actual ? aLocalLima(actual.inicia_en) : '',
    ritmo: String(actual?.ritmo_admision_por_min ?? 500),
    max_compra: String(actual?.max_asientos_por_compra ?? 6),
    max_cuenta: String(actual?.max_asientos_por_cuenta ?? 6),
    funcion_ids: [...(actual?.funcion_ids ?? [])],
  }))
  const [etiquetas, setEtiquetas] = useState<Record<string, string>>({})
  const [sede, setSede] = useState(sedes[0]?.id ?? '')
  const [fecha, setFecha] = useState(() => fechaLima(new Date()))
  const [errores, setErrores] = useState<Record<string, string>>({})
  const accion = useAccion()
  const delServidor = erroresDeCampo(accion.error)
  const error = (campo: string) => errores[campo] ?? delServidor[campo]
  const poner = <K extends keyof FormPreventa>(k: K, v: FormPreventa[K]) => setForm((f) => ({ ...f, [k]: v }))

  const funciones = useDatos(
    async (senal): Promise<FuncionAdmin[] | null> => {
      if (!sede || !fecha || !form.pelicula_id) return null
      const r = await api.get('/api/v1/admin/funciones', { consulta: { sede_id: sede, fecha }, senal })
      return r.items.filter((f) => f.pelicula_id === form.pelicula_id && f.estado === 'programada')
    },
    [sede, fecha, form.pelicula_id],
  )

  function alternar(f: FuncionAdmin, elegida: boolean) {
    const nombreSede = sedes.find((s) => s.id === f.sede_id)?.nombre ?? ''
    setEtiquetas((e) => ({ ...e, [f.id]: `${nombreSede} · Sala ${f.sala_numero} · ${diaYHora(f.inicia_en)} · ${f.formato}` }))
    poner('funcion_ids', elegida ? [...form.funcion_ids, f.id] : form.funcion_ids.filter((x) => x !== f.id))
  }

  async function guardar() {
    const pedido = armarPreventa(form)
    if (!pedido.ok) {
      setErrores(pedido.errores)
      return
    }
    setErrores({})
    const r = await accion.ejecutar(() =>
      actual
        ? api.patch('/api/v1/admin/preventas/{preventa_id}', { ruta: { preventa_id: actual.id }, cuerpo: pedido.cuerpo })
        : api.post('/api/v1/admin/preventas', { cuerpo: pedido.cuerpo }),
    )
    if (r.ok) alTerminar(actual ? `Guardamos los cambios de «${r.valor.nombre}».` : `Creamos la preventa «${r.valor.nombre}»: abre el ${diaYHora(r.valor.inicia_en)}.`)
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-form-preventa">
      <h2 id="titulo-form-preventa">{actual ? `Editar «${actual.nombre}»` : 'Nueva preventa'}</h2>
      <div className="rejilla-gestion">
        <div className="campo">
          <label htmlFor="preventa-pelicula">Película</label>
          <select
            id="preventa-pelicula"
            value={form.pelicula_id}
            aria-invalid={error('pelicula_id') ? true : undefined}
            aria-describedby={error('pelicula_id') ? 'preventa-pelicula-error' : undefined}
            onChange={(e) => setForm((f) => ({ ...f, pelicula_id: e.target.value, funcion_ids: [] }))}
          >
            <option value="">Elige una película</option>
            {peliculas.map((p) => (
              <option key={p.id} value={p.id}>
                {p.titulo}
              </option>
            ))}
          </select>
          {error('pelicula_id') && (
            <span id="preventa-pelicula-error" className="error-campo">
              {error('pelicula_id')}
            </span>
          )}
        </div>
        <Campo id="preventa-nombre" etiqueta="Nombre" valor={form.nombre} maximo={120} error={error('nombre')} alCambiar={(v) => poner('nombre', v)} />
        <Campo
          id="preventa-inicia"
          etiqueta="Abre (hora de Lima)"
          tipo="datetime-local"
          valor={form.inicia_en}
          error={error('inicia_en')}
          alCambiar={(v) => poner('inicia_en', v)}
        />
        <Campo
          id="preventa-ritmo"
          etiqueta="Ritmo (personas por minuto)"
          modo="numeric"
          valor={form.ritmo}
          error={error('ritmo_admision_por_min')}
          alCambiar={(v) => poner('ritmo', v)}
        />
        <Campo
          id="preventa-compra"
          etiqueta="Máximo de asientos por compra"
          modo="numeric"
          valor={form.max_compra}
          error={error('max_asientos_por_compra')}
          alCambiar={(v) => poner('max_compra', v)}
        />
        <Campo
          id="preventa-cuenta"
          etiqueta="Máximo de asientos por cuenta"
          modo="numeric"
          valor={form.max_cuenta}
          error={error('max_asientos_por_cuenta')}
          alCambiar={(v) => poner('max_cuenta', v)}
        />
      </div>

      <fieldset className="casillas-gestion">
        <legend>Funciones de la preventa</legend>
        <p className="meta">
          Solo funciones programadas de la película elegida. Busca por sede y día; lo que marques se suma a la lista.
        </p>
        <div className="rejilla-gestion">
          <div className="campo">
            <label htmlFor="preventa-sede">Sede</label>
            <select id="preventa-sede" value={sede} onChange={(e) => setSede(e.target.value)}>
              {sedes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.nombre}
                </option>
              ))}
            </select>
          </div>
          <Campo id="preventa-fecha" etiqueta="Día" tipo="date" valor={fecha} alCambiar={setFecha} />
        </div>
        {!form.pelicula_id && <p className="meta">Elige primero la película.</p>}
        {form.pelicula_id && funciones.carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Buscando funciones" />}
        {funciones.carga.estado === 'error' && <ErrorConReintento error={funciones.carga.error} reintentar={funciones.reintentar} />}
        {funciones.carga.estado === 'listo' && funciones.carga.datos !== null && (
          funciones.carga.datos.length === 0 ? (
            <p className="meta">Ese día no hay funciones programadas de esta película en esa sede. Prueba otro día.</p>
          ) : (
            <div className="opciones-gestion">
              {funciones.carga.datos.map((f) => (
                <label key={f.id}>
                  <input
                    type="checkbox"
                    checked={form.funcion_ids.includes(f.id)}
                    onChange={(e) => alternar(f, e.target.checked)}
                  />
                  Sala {f.sala_numero} · {hora(f.inicia_en)} · {f.formato}
                </label>
              ))}
            </div>
          )
        )}
        <p className="meta" aria-live="polite">
          {form.funcion_ids.length === 0
            ? 'Aún no eliges funciones.'
            : `${form.funcion_ids.length} ${form.funcion_ids.length === 1 ? 'función elegida' : 'funciones elegidas'}.`}
        </p>
        {form.funcion_ids.length > 0 && (
          <ul className="meta">
            {form.funcion_ids.map((fid) => (
              <li key={fid}>
                {etiquetas[fid] ?? 'Función ya incluida en la preventa'}{' '}
                <button
                  type="button"
                  className="boton-enlace"
                  aria-label={`Quitar, ${etiquetas[fid] ?? 'función ya incluida'}`}
                  onClick={() => poner('funcion_ids', form.funcion_ids.filter((x) => x !== fid))}
                >
                  Quitar
                </button>
              </li>
            ))}
          </ul>
        )}
        {error('funcion_ids') && <p className="error-campo">{error('funcion_ids')}</p>}
      </fieldset>

      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'preventa' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="button" className="boton" onClick={() => void guardar()} disabled={accion.ocupado}>
          {accion.ocupado ? 'Guardando…' : actual ? 'Guardar la preventa' : 'Crear la preventa'}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
    </section>
  )
}
