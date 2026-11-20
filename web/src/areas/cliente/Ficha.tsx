// Paso 1 del flujo de compra (E12 §2): ficha de la película; se elige sede, día y horario.
// En pantallas anchas el póster acompaña en una columna lateral mientras se eligen los horarios; en
// el celular va pequeño junto al título y todo lo demás se apila debajo.
import './ficha.css'

import { Link, useParams, useSearchParams } from 'react-router'

import { api } from '../../api/cliente'
import type { FuncionResumen } from '../../api/tipos'
import { useDatos } from '../../componentes/datos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { capitalizar, diaDeFecha, diaYHora, duracion, fechaLima, hora, idioma, menorMonto, soles } from '../../componentes/formatos'
import { Poster } from '../../componentes/Poster'
import { Titulo } from '../../componentes/Titulo'
import type { FuncionElegida } from './asientos/Asientos'
import { recordarSede, sedeRecordada } from './sede'
import { Desplazable } from '../../componentes/Desplazable'
import { avisoDeButacas, nivelDeButacas, ocupacion } from './funciones'

export function Ficha() {
  const { id = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/peliculas/{pelicula_id}', { ruta: { pelicula_id: id }, senal }),
    [id],
  )
  const funciones = carga.estado === 'listo' ? carga.datos.funciones : []

  const vistas = new Map<string, FuncionResumen['sede']>()
  for (const f of funciones) vistas.set(f.sede.id, f.sede)
  const sedes = [...vistas.values()].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'))
  const pedida = params.get('sede') ?? sedeRecordada()
  const sede = sedes.find((s) => s.id === pedida) ?? sedes[0]

  const enSede = funciones.filter((f) => f.sede.id === sede?.id)
  const dias = [...new Set(enSede.map((f) => fechaLima(f.inicia_en)))].sort()
  const dia = dias.find((d) => d === params.get('fecha')) ?? dias[0]
  const horarios = enSede
    .filter((f) => fechaLima(f.inicia_en) === dia)
    .sort((a, b) => a.inicia_en.localeCompare(b.inicia_en))
  const elegida = horarios.find((f) => f.id === params.get('funcion'))

  function cambiar(valores: Record<string, string | null>) {
    const nuevos = new URLSearchParams(params)
    for (const [clave, valor] of Object.entries(valores)) {
      if (valor === null) nuevos.delete(clave)
      else nuevos.set(clave, valor)
    }
    if (valores.sede) recordarSede(valores.sede)
    setParams(nuevos, { replace: true })
  }

  if (carga.estado === 'cargando') {
    return (
      <>
        <Titulo texto="Película">Cargando la película</Titulo>
        <Esqueleto etiqueta="Cargando la película" />
      </>
    )
  }
  if (carga.estado === 'error') {
    return (
      <>
        <Titulo texto="Película">Película</Titulo>
        <ErrorConReintento error={carga.error} reintentar={reintentar} />
      </>
    )
  }

  const { pelicula } = carga.datos
  const desde = menorMonto(funciones.map((f) => f.precio_desde))
  const diasTotales = new Set(funciones.map((f) => fechaLima(f.inicia_en))).size
  return (
    <>
      <p className="meta">
        <Link to="/">‹ Cartelera</Link> · Paso 1 de 5
      </p>
      <div className="ficha">
        <div className="ficha-telon" aria-hidden="true">
          {pelicula.poster_url && <img src={pelicula.poster_url} alt="" />}
        </div>
        <div className="ficha-poster">
          <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
        </div>
        <div className="ficha-titulos">
          <Titulo texto={pelicula.titulo}>{pelicula.titulo}</Titulo>
          <p className="ficha-meta">
            <span className="ficha-sello">{pelicula.clasificacion}</span>
            <span>{duracion(pelicula.duracion_min)}</span>
            {pelicula.generos.length > 0 && <span>{pelicula.generos.map(capitalizar).join(' · ')}</span>}
          </p>
          {desde && <p className="ficha-precio">Entradas desde {soles(desde)}</p>}
        </div>

        <div className="ficha-cuerpo">
          <section className="ficha-sinopsis" aria-labelledby="titulo-sinopsis">
            <h2 id="titulo-sinopsis">Sinopsis</h2>
            <p>{pelicula.sinopsis}</p>
          </section>

          <dl className="ficha-tecnica">
            <div>
              <dt>Clasificación</dt>
              <dd>{pelicula.clasificacion}</dd>
            </div>
            <div>
              <dt>Duración</dt>
              <dd>{duracion(pelicula.duracion_min)}</dd>
            </div>
            {pelicula.estreno_en && (
              <div>
                <dt>Estreno</dt>
                <dd>{diaDeFecha(pelicula.estreno_en)}</dd>
              </div>
            )}
            {funciones.length > 0 && (
              <div>
                <dt>A la venta</dt>
                <dd>
                  {sedes.length === 1 ? '1 sede' : `${sedes.length} sedes`} ·{' '}
                  {diasTotales === 1 ? '1 día' : `${diasTotales} días`}
                </dd>
              </div>
            )}
          </dl>

          {funciones.length === 0 ? (
            <Vacio titulo="No hay funciones a la venta para esta película">
              <p>Vuelve pronto o mira otras películas de la cartelera.</p>
              <Link to="/" className="boton secundario">
                Ver la cartelera
              </Link>
            </Vacio>
          ) : (
            <>
              <section className="seccion ficha-eleccion" aria-labelledby="titulo-donde">
                <h2 id="titulo-donde">Elige sede, día y horario</h2>
                <div className="campo">
                  <label htmlFor="sede-ficha">Sede</label>
                  <select
                    id="sede-ficha"
                    value={sede?.id ?? ''}
                    onChange={(e) => cambiar({ sede: e.target.value, fecha: null, funcion: null })}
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
                      onClick={() => cambiar({ fecha: d, funcion: null })}
                    >
                      {diaDeFecha(d)}
                    </button>
                  ))}
                </Desplazable>
                <div role="group" aria-label="Horario" className="horarios">
                  {horarios.map((f) => {
                    const aviso = avisoDeButacas(f.disponibilidad)
                    return (
                      // El nombre accesible empieza por la hora y nombra la sala: así lo buscan las
                      // pruebas y así lo oye un lector de pantalla.
                      <button
                        key={f.id}
                        type="button"
                        className="horario ficha-horario"
                        data-nivel={nivelDeButacas(f.disponibilidad)}
                        aria-pressed={f.id === elegida?.id}
                        onClick={() => cambiar({ funcion: f.id })}
                      >
                        <strong>{hora(f.inicia_en)}</strong>
                        <span>
                          {f.formato} · {idioma(f.idioma)} · Sala {f.sala.numero}
                        </span>
                        {f.precio_desde && <span>Desde {soles(f.precio_desde)}</span>}
                        {aviso && <span className="ficha-aviso">{aviso}</span>}
                        <Cupo funcion={f} />
                      </button>
                    )
                  })}
                </div>
              </section>

              {elegida && (
                <section className="resumen-funcion ficha-resumen" aria-labelledby="titulo-funcion" aria-live="polite">
                  <h2 id="titulo-funcion">Tu función</h2>
                  <dl>
                    <dt>Cuándo</dt>
                    <dd>{diaYHora(elegida.inicia_en)}</dd>
                    <dt>Dónde</dt>
                    <dd>
                      {elegida.sede.nombre} · Sala {elegida.sala.numero}
                    </dd>
                    <dt>Formato</dt>
                    <dd>
                      {elegida.formato} · {idioma(elegida.idioma)}
                    </dd>
                    <dt>Asientos libres</dt>
                    <dd>
                      {elegida.disponibilidad.libres} de {elegida.disponibilidad.capacidad}
                      <Cupo funcion={elegida} />
                    </dd>
                    {elegida.precio_desde && (
                      <>
                        <dt>Precio</dt>
                        <dd>Desde {soles(elegida.precio_desde)}</dd>
                      </>
                    )}
                  </dl>
                  <Link
                    to={`/funcion/${elegida.id}/asientos`}
                    state={
                      {
                        pelicula_id: pelicula.id,
                        titulo: pelicula.titulo,
                        inicia_en: elegida.inicia_en,
                        sede: elegida.sede.nombre,
                        sala: elegida.sala.numero,
                      } satisfies FuncionElegida
                    }
                    className="boton ancho"
                  >
                    Elegir asientos
                  </Link>
                </section>
              )}
            </>
          )}
        </div>
      </div>

      {sede && dia && <OtrasPeliculas sedeId={sede.id} sedeNombre={sede.nombre} fecha={dia} actual={pelicula.id} />}
    </>
  )
}

/** Barrita de ocupación de la sala: decorativa; el número lo dice el texto de al lado. */
function Cupo({ funcion }: { funcion: FuncionResumen }) {
  return (
    <span
      className="ficha-cupo"
      aria-hidden="true"
      style={{ '--ocupado': ocupacion(funcion.disponibilidad) } as React.CSSProperties}
    />
  )
}

/** Carril con las demás películas de la misma sede y día, para seguir mirando sin volver atrás. */
function OtrasPeliculas({
  sedeId,
  sedeNombre,
  fecha,
  actual,
}: {
  sedeId: string
  sedeNombre: string
  fecha: string
  actual: string
}) {
  const { carga } = useDatos(
    (senal) => api.get('/api/v1/cartelera', { consulta: { sede_id: sedeId, fecha }, senal }),
    [sedeId, fecha],
  )
  // Es un extra: si falla o no hay otras, no se muestra nada.
  if (carga.estado !== 'listo') return null
  const otras = carga.datos.peliculas.filter((p) => p.pelicula.id !== actual)
  if (otras.length === 0) return null
  return (
    <section className="seccion ficha-otras" aria-labelledby="titulo-otras">
      <h2 id="titulo-otras">Otras películas en {sedeNombre}</h2>
      <Desplazable className="ficha-carril" role="list">
        {otras.map(({ pelicula, funciones }) => (
          <div role="listitem" key={pelicula.id} className="ficha-otra">
            <Link to={`/pelicula/${pelicula.id}?sede=${sedeId}&fecha=${fecha}`} className="ficha-otra-enlace">
              {/* El título ya nombra el enlace: el póster no lo repite. */}
              <span aria-hidden="true">
                <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
              </span>
              <span className="ficha-otra-titulo">{pelicula.titulo}</span>
              <span className="ficha-otra-meta">
                {pelicula.clasificacion} · {funciones.length === 1 ? '1 función' : `${funciones.length} funciones`}
              </span>
            </Link>
          </div>
        ))}
      </Desplazable>
    </section>
  )
}
