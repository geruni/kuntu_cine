// Catálogo: funciones de la sede (E12 §3; E07 §12; E09 §8; RF-OPE-01, 02; RN-01 a 03; S-20).
// Lista del día, alta, cancelación y reprogramación (las dos con confirmación) y enlace a los
// bloqueos. La sede es la de la sesión; quien no tiene sede (gerencia, solo lectura) la elige.
// `compras_afectadas` llega con la respuesta de la cancelación: la API no lo da antes (duda 302).
import { useState } from 'react'
import { Link } from 'react-router'

import { api } from '../../../api/cliente'
import type { FuncionAdmin, Pelicula, SalaAdmin, Sede } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useSesion } from '../../../componentes/contextoSesion'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, diaYHora, fechaLima, hora, idioma } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto, Campo } from '../comun/Campo'
import { accionesDeFuncion, desdeLocalLima, ESTADO_FUNCION, textoEstado } from '../comun/logica'
import { Cronograma } from './Cronograma'
import { armarFuncion, IDIOMAS_FUNCION, motivoValido, textoCancelada, TIPOS_SALA, type FormFuncion } from './logica'

type Dialogo = { tipo: 'cancelar' | 'reprogramar'; f: FuncionAdmin } | null

export default function Funciones() {
  const { cuenta } = useSesion()
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const [sedeElegida, setSedeElegida] = useState('')
  const sedeId = cuenta?.sede_id ?? sedeElegida
  const [fecha, setFecha] = useState(() => fechaLima(new Date()))
  const listaSedes: Sede[] = sedes.carga.estado === 'listo' ? sedes.carga.datos.items : []
  const nombreSede = listaSedes.find((s) => s.id === sedeId)?.nombre

  return (
    <>
      <Titulo texto="Funciones">Funciones</Titulo>
      <p className="meta">
        {nombreSede ? `Funciones de ${nombreSede}. ` : ''}Programa funciones, cancélalas o reprográmalas, y bloquea
        asientos. Cancelar avisa a cada comprador y le ofrece reembolso o cambio.
      </p>
      <div className="rejilla-gestion">
        {!cuenta?.sede_id && (
          <div className="campo">
            <label htmlFor="funciones-sede">Sede</label>
            <select id="funciones-sede" value={sedeElegida} onChange={(e) => setSedeElegida(e.target.value)}>
              <option value="">Elige una sede</option>
              {listaSedes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.nombre}
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="dia-funciones-gestion">
          <Campo
            id="funciones-fecha"
            etiqueta="Día"
            tipo="date"
            valor={fecha}
            ayuda={fecha ? diaDeFecha(fecha) : undefined}
            alCambiar={setFecha}
          />
          {/* Pasar de un día al otro sin abrir el calendario. */}
          <div className="acciones-gestion saltos-dia-gestion" role="group" aria-label="Cambiar de día">
            <button type="button" className="boton secundario boton-chico-gestion" disabled={!fecha} onClick={() => setFecha(moverDia(fecha, -1))}>
              ‹ Anterior
            </button>
            <button type="button" className="boton secundario boton-chico-gestion" onClick={() => setFecha(fechaLima(new Date()))}>
              Hoy
            </button>
            <button type="button" className="boton secundario boton-chico-gestion" disabled={!fecha} onClick={() => setFecha(moverDia(fecha, 1))}>
              Siguiente ›
            </button>
          </div>
        </div>
      </div>
      {sedeId ? (
        <DeLaSede key={`${sedeId}-${fecha}`} sedeId={sedeId} fecha={fecha} />
      ) : (
        <p className="alerta info">Elige una sede para ver sus funciones.</p>
      )}
    </>
  )
}

/** "2026-11-20" ± n días, en el calendario de Lima (mediodía, para no cruzar de día). */
function moverDia(fecha: string, n: number): string {
  return fechaLima(new Date(new Date(`${fecha}T12:00:00-05:00`).getTime() + n * 86_400_000))
}

/** Cuántas funciones hay en cada estado, en el orden de ESTADO_FUNCION. */
function ResumenEstados({ funciones }: { funciones: FuncionAdmin[] }) {
  const cuenta = new Map<string, number>()
  for (const f of funciones) cuenta.set(f.estado, (cuenta.get(f.estado) ?? 0) + 1)
  const salas = new Set(funciones.map((f) => f.sala_numero)).size
  return (
    <dl className="resumen-gestion">
      <div>
        <dt>Funciones</dt>
        <dd>{funciones.length}</dd>
      </div>
      <div>
        <dt>Salas en uso</dt>
        <dd>{salas}</dd>
      </div>
      {Object.keys(ESTADO_FUNCION)
        .filter((e) => cuenta.has(e))
        .map((e) => (
          <div key={e}>
            <dt>{textoEstado(ESTADO_FUNCION, e)}</dt>
            <dd>{cuenta.get(e)}</dd>
          </div>
        ))}
    </dl>
  )
}

function DeLaSede({ sedeId, fecha }: { sedeId: string; fecha: string }) {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos(
    async (senal) => {
      const [funciones, salas, peliculas] = await Promise.all([
        api.get('/api/v1/admin/funciones', { consulta: { sede_id: sedeId, fecha }, senal }),
        api.get('/api/v1/admin/salas', { consulta: { sede_id: sedeId }, senal }).catch(() => ({ items: [] as SalaAdmin[] })),
        api.get('/api/v1/peliculas', { senal }),
      ])
      return { funciones: funciones.items, salas: salas.items, peliculas: peliculas.items }
    },
    [sedeId, fecha, vuelta],
  )
  const [dialogo, setDialogo] = useState<Dialogo>(null)
  const [motivo, setMotivo] = useState('')
  const [nuevoInicio, setNuevoInicio] = useState('')
  const [nuevaSala, setNuevaSala] = useState('')
  const [errorDialogo, setErrorDialogo] = useState<string | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const [creando, setCreando] = useState(false)
  const accion = useAccion()
  const [accionHecha, setAccionHecha] = useState<'cancelar_funcion' | 'reprogramar'>('cancelar_funcion')

  function abrir(tipo: 'cancelar' | 'reprogramar', f: FuncionAdmin) {
    accion.limpiar()
    setHecho(null)
    setMotivo('')
    setNuevoInicio('')
    setNuevaSala('')
    setErrorDialogo(null)
    setDialogo({ tipo, f })
  }

  async function confirmar() {
    if (!dialogo) return
    const { tipo, f } = dialogo
    if (!motivoValido(motivo)) {
      setErrorDialogo('Escribe el motivo: lo verán los compradores en el aviso.')
      return
    }
    const inicio = tipo === 'reprogramar' ? desdeLocalLima(nuevoInicio) : null
    if (tipo === 'reprogramar' && !inicio) {
      setErrorDialogo('Escribe el nuevo día y hora.')
      return
    }
    setDialogo(null)
    setAccionHecha(tipo === 'cancelar' ? 'cancelar_funcion' : 'reprogramar')
    if (tipo === 'cancelar') {
      const r = await accion.ejecutar(() =>
        api.post('/api/v1/admin/funciones/{funcion_id}/cancelacion', {
          ruta: { funcion_id: f.id },
          cuerpo: { motivo: motivo.trim() },
        }),
      )
      if (r.ok) {
        setHecho(textoCancelada(f.titulo, f.inicia_en, r.valor.compras_afectadas))
        setVuelta((v) => v + 1)
      }
    } else {
      const r = await accion.ejecutar(() =>
        api.post('/api/v1/admin/funciones/{funcion_id}/reprogramacion', {
          ruta: { funcion_id: f.id },
          cuerpo: { inicia_en: inicio!, motivo: motivo.trim(), ...(nuevaSala ? { sala_id: nuevaSala } : {}) },
        }),
      )
      if (r.ok) {
        setHecho(
          `Reprogramamos «${f.titulo}»: la nueva función es el ${diaYHora(r.valor.inicia_en)} en la sala ${r.valor.sala_numero}. La anterior quedó cancelada y sus compradores recibirán la nueva como sugerencia.`,
        )
        setVuelta((v) => v + 1)
      }
    }
  }

  return (
    <>
      <div role="status" aria-live="polite">
        {accion.ocupado && <p className="alerta info">Enviando…</p>}
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: accionHecha })}
        </p>
      )}
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando las funciones" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <>
          <section className="bloque-gestion" aria-labelledby="titulo-funciones-dia">
            <h2 id="titulo-funciones-dia">Funciones del {diaDeFecha(fecha)}</h2>
            {carga.datos.funciones.length === 0 ? (
              <Vacio titulo="No hay funciones ese día">
                <p>Elige otro día o programa una con "Nueva función".</p>
              </Vacio>
            ) : (
              <>
              <ResumenEstados funciones={carga.datos.funciones} />
              <Cronograma funciones={carga.datos.funciones} />
              <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de funciones del día">
                <table className="tabla-gestion">
                  <thead>
                    <tr>
                      <th scope="col">Hora</th>
                      <th scope="col">Película</th>
                      <th scope="col">Sala</th>
                      <th scope="col">Formato</th>
                      <th scope="col">Estado</th>
                      <th scope="col">Acciones</th>
                    </tr>
                  </thead>
                  <tbody>
                    {carga.datos.funciones.map((f) => {
                      const a = accionesDeFuncion(f.estado)
                      const nombre = `${f.titulo} de las ${hora(f.inicia_en)}`
                      return (
                        <tr key={f.id}>
                          <td className="cifra-gestion">{hora(f.inicia_en)}</td>
                          <th scope="row">{f.titulo}</th>
                          <td className="cifra-gestion">Sala {f.sala_numero}</td>
                          <td>
                            {f.formato} · {idioma(f.idioma)}
                          </td>
                          <td>
                            <span className="estado-gestion">{textoEstado(ESTADO_FUNCION, f.estado)}</span>
                          </td>
                          <td className="acciones-celda-gestion">
                            <div className="acciones-gestion">
                              {a.bloquear && (
                                <Link className="boton secundario" to={`/gestion/funciones/${f.id}/bloqueos`} aria-label={`Bloqueos, ${nombre}`}>
                                  Bloqueos
                                </Link>
                              )}
                              {a.reprogramar && (
                                <button
                                  type="button"
                                  className="boton secundario"
                                  aria-label={`Reprogramar, ${nombre}`}
                                  disabled={accion.ocupado}
                                  onClick={() => abrir('reprogramar', f)}
                                >
                                  Reprogramar
                                </button>
                              )}
                              {a.cancelar && (
                                <button
                                  type="button"
                                  className="boton peligro"
                                  aria-label={`Cancelar, ${nombre}`}
                                  disabled={accion.ocupado}
                                  onClick={() => abrir('cancelar', f)}
                                >
                                  Cancelar
                                </button>
                              )}
                              {!a.cancelar && <span className="meta">—</span>}
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              </>
            )}
            <div className="acciones-gestion">
              <button type="button" className="boton secundario" onClick={() => setCreando(true)} disabled={creando}>
                Nueva función
              </button>
            </div>
          </section>
          {creando && (
            <NuevaFuncion
              salas={carga.datos.salas}
              peliculas={carga.datos.peliculas}
              fecha={fecha}
              alTerminar={(f) => {
                setCreando(false)
                setHecho(`Programamos «${f.titulo}» el ${diaYHora(f.inicia_en)} en la sala ${f.sala_numero}.`)
                setVuelta((v) => v + 1)
              }}
              alCancelar={() => setCreando(false)}
            />
          )}
          <Confirmar
            abierto={dialogo !== null}
            titulo={
              dialogo ? `${dialogo.tipo === 'cancelar' ? 'Cancelar' : 'Reprogramar'} «${dialogo.f.titulo}» de las ${hora(dialogo.f.inicia_en)}` : 'Función'
            }
            textoConfirmar={dialogo?.tipo === 'reprogramar' ? 'Reprogramar la función' : 'Cancelar la función'}
            textoVolver="Volver"
            peligro
            alCerrar={() => setDialogo(null)}
            alConfirmar={() => void confirmar()}
          >
            {dialogo && (
              <>
                <p>
                  {dialogo.tipo === 'cancelar'
                    ? 'La función deja de venderse ya. Cada comprador recibe un aviso para elegir reembolso o cambio de función; si no elige, se le reembolsa. No se puede deshacer.'
                    : 'Se crea una función nueva con la misma película y esta queda cancelada. A cada comprador se le sugiere la nueva y puede elegir reembolso o cambio. No se puede deshacer.'}
                </p>
                {dialogo.tipo === 'reprogramar' && (
                  <>
                    <Campo
                      id="reprog-inicio"
                      etiqueta="Nuevo inicio (hora de Lima)"
                      tipo="datetime-local"
                      valor={nuevoInicio}
                      alCambiar={setNuevoInicio}
                    />
                    <div className="campo">
                      <label htmlFor="reprog-sala">Sala</label>
                      <select id="reprog-sala" value={nuevaSala} onChange={(e) => setNuevaSala(e.target.value)}>
                        <option value="">La misma (sala {dialogo.f.sala_numero})</option>
                        {carga.datos.salas
                          .filter((s) => s.id !== dialogo.f.sala_id && s.activa)
                          .map((s) => (
                            <option key={s.id} value={s.id}>
                              Sala {s.numero} · {TIPOS_SALA[s.tipo] ?? s.tipo}
                            </option>
                          ))}
                      </select>
                    </div>
                  </>
                )}
                <AreaTexto
                  id="funcion-motivo"
                  etiqueta="Motivo"
                  valor={motivo}
                  maximo={500}
                  ayuda="Lo verán los compradores en el aviso."
                  error={errorDialogo ?? undefined}
                  alCambiar={(v) => {
                    setMotivo(v)
                    setErrorDialogo(null)
                  }}
                />
              </>
            )}
          </Confirmar>
        </>
      )}
    </>
  )
}

function NuevaFuncion({
  salas,
  peliculas,
  fecha,
  alTerminar,
  alCancelar,
}: {
  salas: SalaAdmin[]
  peliculas: Pelicula[]
  fecha: string
  alTerminar: (f: FuncionAdmin) => void
  alCancelar: () => void
}) {
  const [form, setForm] = useState<FormFuncion>({
    pelicula_id: '',
    sala_id: '',
    inicia_en: `${fecha}T19:30`,
    formato: '2D',
    idioma: 'doblada',
  })
  const [errores, setErrores] = useState<Record<string, string>>({})
  const accion = useAccion()
  const delServidor = erroresDeCampo(accion.error)
  const error = (c: string) => errores[c] ?? delServidor[c]
  const poner = <K extends keyof FormFuncion>(k: K, v: FormFuncion[K]) => setForm((f) => ({ ...f, [k]: v }))

  async function crear() {
    const p = armarFuncion(form)
    if (!p.ok) {
      setErrores(p.errores)
      return
    }
    setErrores({})
    const r = await accion.ejecutar(() => api.post('/api/v1/admin/funciones', { cuerpo: p.cuerpo }))
    if (r.ok) alTerminar(r.valor)
  }

  const select = (id: string, etiqueta: string, campo: keyof FormFuncion, opciones: { valor: string; texto: string }[]) => (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <select
        id={id}
        value={form[campo]}
        aria-invalid={error(campo) ? true : undefined}
        aria-describedby={error(campo) ? `${id}-error` : undefined}
        onChange={(e) => poner(campo, e.target.value as never)}
      >
        {opciones.map((o) => (
          <option key={o.valor} value={o.valor}>
            {o.texto}
          </option>
        ))}
      </select>
      {error(campo) && (
        <span id={`${id}-error`} className="error-campo">
          {error(campo)}
        </span>
      )}
    </div>
  )

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-nueva-funcion">
      <h2 id="titulo-nueva-funcion">Nueva función</h2>
      <p className="meta">
        Entre las 11:00 y las 23:30, sin cruzarse con otra función de la sala (contando publicidad y limpieza). El 3D solo
        en salas 3D.
      </p>
      <div className="rejilla-gestion">
        {select('nueva-pelicula', 'Película', 'pelicula_id', [
          { valor: '', texto: 'Elige una película' },
          ...peliculas.map((p) => ({ valor: p.id, texto: p.titulo })),
        ])}
        {select('nueva-sala', 'Sala', 'sala_id', [
          { valor: '', texto: 'Elige una sala' },
          ...salas.filter((s) => s.activa).map((s) => ({ valor: s.id, texto: `Sala ${s.numero} · ${TIPOS_SALA[s.tipo] ?? s.tipo}` })),
        ])}
        <Campo
          id="nueva-inicio"
          etiqueta="Inicio (hora de Lima)"
          tipo="datetime-local"
          valor={form.inicia_en}
          error={error('inicia_en')}
          alCambiar={(v) => poner('inicia_en', v)}
        />
        {select('nueva-formato', 'Formato', 'formato', [
          { valor: '2D', texto: '2D' },
          { valor: '3D', texto: '3D' },
        ])}
        {select('nueva-idioma', 'Idioma', 'idioma', IDIOMAS_FUNCION.map((i) => ({ valor: i.valor, texto: i.texto })))}
      </div>
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'crear_funcion' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="button" className="boton" onClick={() => void crear()} disabled={accion.ocupado}>
          {accion.ocupado ? 'Programando…' : 'Programar la función'}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
    </section>
  )
}
