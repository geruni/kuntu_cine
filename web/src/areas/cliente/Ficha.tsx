// Paso 1 del flujo de compra (E12 §2): ficha de la película; se elige sede, día y horario.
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
  return (
    <>
      <p className="meta">
        <Link to="/">‹ Cartelera</Link> · Paso 1 de 5
      </p>
      <div className="ficha-cabecera">
        <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
        <div className="datos">
          <Titulo texto={pelicula.titulo}>{pelicula.titulo}</Titulo>
          <p className="meta">
            {pelicula.clasificacion} · {duracion(pelicula.duracion_min)}
            {pelicula.generos.length > 0 && ` · ${pelicula.generos.map(capitalizar).join(', ')}`}
          </p>
          <p>{pelicula.sinopsis}</p>
          {desde && <p className="precio">Entradas desde {soles(desde)}</p>}
        </div>
      </div>

      {funciones.length === 0 ? (
        <Vacio titulo="No hay funciones a la venta para esta película">
          <p>Vuelve pronto o mira otras películas de la cartelera.</p>
          <Link to="/" className="boton secundario">
            Ver la cartelera
          </Link>
        </Vacio>
      ) : (
        <>
          <section className="seccion" aria-labelledby="titulo-donde">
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
              {horarios.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  className="horario"
                  aria-pressed={f.id === elegida?.id}
                  onClick={() => cambiar({ funcion: f.id })}
                >
                  <strong>{hora(f.inicia_en)}</strong>
                  <span>
                    {f.formato} · {idioma(f.idioma)} · Sala {f.sala.numero}
                  </span>
                  {f.precio_desde && <span>Desde {soles(f.precio_desde)}</span>}
                </button>
              ))}
            </div>
          </section>

          {elegida && (
            <section className="resumen-funcion" aria-labelledby="titulo-funcion" aria-live="polite">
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
    </>
  )
}
