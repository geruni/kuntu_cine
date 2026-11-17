// Catálogo: películas (E12 §3; E07 §12; RF-OPE-01). Lista, alta y cambio. Una película no se borra:
// se desactiva (deja de verse en la cartelera; sus funciones siguen).
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { PeliculaAdmin } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { useDatos } from '../../../componentes/datos'
import { erroresDeCampo, mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaDeFecha, duracion } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto, Campo } from '../comun/Campo'
import { armarPelicula, CLASIFICACIONES, formDePelicula, type FormPelicula } from './logica'

type Edicion = { tipo: 'nueva' } | { tipo: 'cambio'; actual: PeliculaAdmin } | null

export default function Peliculas() {
  const [vuelta, setVuelta] = useState(0)
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/admin/peliculas', { senal }), [vuelta])
  const [edicion, setEdicion] = useState<Edicion>(null)
  const [hecho, setHecho] = useState<string | null>(null)

  return (
    <>
      <Titulo texto="Películas">Películas</Titulo>
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      {carga.estado === 'cargando' && <Esqueleto filas={3} etiqueta="Cargando las películas" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <section className="bloque-gestion" aria-labelledby="titulo-peliculas">
          <h2 id="titulo-peliculas">Catálogo</h2>
          {carga.datos.items.length === 0 ? (
            <Vacio titulo="Todavía no hay películas">
              <p>Agrega la primera con "Nueva película" para poder programar funciones.</p>
            </Vacio>
          ) : (
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de películas">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Título</th>
                    <th scope="col">Clasificación</th>
                    <th scope="col">Duración</th>
                    <th scope="col">Estreno</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Cambiar</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.items.map((p) => (
                    <tr key={p.id}>
                      <th scope="row">
                        {p.titulo}
                        <br />
                        <span className="meta">{p.generos.join(', ')}</span>
                      </th>
                      <td>{p.clasificacion}</td>
                      <td className="cifra-gestion">{duracion(p.duracion_min)}</td>
                      <td className="cifra-gestion">{p.estreno_en ? diaDeFecha(p.estreno_en) : '—'}</td>
                      <td>
                        <span className="estado-gestion">{p.activa ? 'Activa' : 'Inactiva'}</span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="boton secundario"
                          aria-label={`Editar, ${p.titulo}`}
                          onClick={() => {
                            setHecho(null)
                            setEdicion({ tipo: 'cambio', actual: p })
                          }}
                        >
                          Editar
                        </button>
                      </td>
                    </tr>
                  ))}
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
              Nueva película
            </button>
          </div>
        </section>
      )}
      {edicion && (
        <FormularioPelicula
          key={edicion.tipo === 'nueva' ? 'nueva' : edicion.actual.id}
          actual={edicion.tipo === 'cambio' ? edicion.actual : null}
          alTerminar={(t) => {
            setEdicion(null)
            setHecho(t)
            setVuelta((v) => v + 1)
          }}
          alCancelar={() => setEdicion(null)}
        />
      )}
    </>
  )
}

function FormularioPelicula({
  actual,
  alTerminar,
  alCancelar,
}: {
  actual: PeliculaAdmin | null
  alTerminar: (texto: string) => void
  alCancelar: () => void
}) {
  const [form, setForm] = useState<FormPelicula>(() => formDePelicula(actual))
  const [errores, setErrores] = useState<Record<string, string>>({})
  const accion = useAccion()
  const delServidor = erroresDeCampo(accion.error)
  const error = (c: string) => errores[c] ?? delServidor[c]
  const poner = <K extends keyof FormPelicula>(k: K, v: FormPelicula[K]) => setForm((f) => ({ ...f, [k]: v }))

  async function guardar() {
    const p = armarPelicula(form)
    if (!p.ok) {
      setErrores(p.errores)
      return
    }
    setErrores({})
    const r = await accion.ejecutar(() =>
      actual
        ? api.patch('/api/v1/admin/peliculas/{pelicula_id}', {
            ruta: { pelicula_id: actual.id },
            cuerpo: { ...p.cuerpo, activa: form.activa },
          })
        : api.post('/api/v1/admin/peliculas', { cuerpo: p.cuerpo }),
    )
    if (r.ok) alTerminar(actual ? `Guardamos los cambios de «${r.valor.titulo}».` : `Agregamos «${r.valor.titulo}» al catálogo.`)
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-form-pelicula">
      <h2 id="titulo-form-pelicula">{actual ? `Editar «${actual.titulo}»` : 'Nueva película'}</h2>
      <div className="rejilla-gestion">
        <Campo id="peli-titulo" etiqueta="Título" valor={form.titulo} maximo={200} error={error('titulo')} alCambiar={(v) => poner('titulo', v)} />
        <Campo
          id="peli-duracion"
          etiqueta="Duración (minutos)"
          modo="numeric"
          valor={form.duracion_min}
          error={error('duracion_min')}
          alCambiar={(v) => poner('duracion_min', v)}
        />
        <div className="campo">
          <label htmlFor="peli-clasificacion">Clasificación</label>
          <select id="peli-clasificacion" value={form.clasificacion} onChange={(e) => poner('clasificacion', e.target.value)}>
            {CLASIFICACIONES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <Campo
          id="peli-generos"
          etiqueta="Géneros"
          valor={form.generos}
          ayuda="Separados por comas, como «drama, aventura»."
          error={error('generos')}
          alCambiar={(v) => poner('generos', v)}
        />
        <Campo id="peli-estreno" etiqueta="Estreno" tipo="date" valor={form.estreno_en} error={error('estreno_en')} alCambiar={(v) => poner('estreno_en', v)} />
        <Campo
          id="peli-poster"
          etiqueta="Dirección del póster"
          valor={form.poster_url}
          maximo={500}
          error={error('poster_url')}
          alCambiar={(v) => poner('poster_url', v)}
        />
        <Campo
          id="peli-popularidad"
          etiqueta="Popularidad estimada (0 a 1)"
          modo="decimal"
          valor={form.popularidad_estimada}
          ayuda="La usa el pronóstico mientras no hay ventas."
          error={error('popularidad_estimada')}
          alCambiar={(v) => poner('popularidad_estimada', v)}
        />
      </div>
      <AreaTexto id="peli-sinopsis" etiqueta="Sinopsis" valor={form.sinopsis} maximo={4000} error={error('sinopsis')} alCambiar={(v) => poner('sinopsis', v)} />
      {actual && (
        <label className="casilla">
          <input type="checkbox" checked={form.activa} onChange={(e) => poner('activa', e.target.checked)} />
          <span>Activa (se ve en la cartelera)</span>
        </label>
      )}
      {accion.error !== null && (
        <p className="alerta error" role="alert">
          {mensajeDeError(accion.error, { accion: 'gestion' })}
        </p>
      )}
      <div className="acciones-gestion">
        <button type="button" className="boton" onClick={() => void guardar()} disabled={accion.ocupado}>
          {accion.ocupado ? 'Guardando…' : actual ? 'Guardar la película' : 'Agregar la película'}
        </button>
        <button type="button" className="boton secundario" onClick={alCancelar}>
          Cancelar
        </button>
      </div>
    </section>
  )
}
