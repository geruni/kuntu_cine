// Cartelera y búsqueda (E12 §3, RF-CLI-01): sede, día y películas con sus horarios.
import { Link, useNavigate, useSearchParams } from 'react-router'

import { api } from '../../api/cliente'
import type { FuncionResumen, PeliculaCorta, Sede } from '../../api/tipos'
import { useDatos } from '../../componentes/datos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { diaDeFecha, duracion, fechaLima, hora, menorMonto, proximosDias, soles } from '../../componentes/formatos'
import { Buscador } from '../../componentes/Buscador'
import { Poster } from '../../componentes/Poster'
import { Titulo } from '../../componentes/Titulo'
import { recordarSede, sedeRecordada } from './sede'
import { Desplazable } from '../../componentes/Desplazable'

export function Cartelera() {
  const [params, setParams] = useSearchParams()
  const navegar = useNavigate()
  const sedes = useDatos((senal) => api.get('/api/v1/sedes', { senal }), [])
  const lista: Sede[] = sedes.carga.estado === 'listo' ? sedes.carga.datos.items : []
  const pedida = params.get('sede') ?? sedeRecordada()
  const sede = lista.find((s) => s.id === pedida) ?? lista[0]
  const fecha = params.get('fecha') ?? undefined

  const cartelera = useDatos(
    (senal) =>
      sede ? api.get('/api/v1/cartelera', { consulta: { sede_id: sede.id, fecha }, senal }) : new Promise<never>(() => {}),
    [sede?.id, fecha],
  )
  const dias = proximosDias(new Date(), 7)
  const diaElegido = fecha ?? (cartelera.carga.estado === 'listo' ? cartelera.carga.datos.fecha : fechaLima(new Date()))

  function cambiar(clave: 'sede' | 'fecha', valor: string) {
    const nuevos = new URLSearchParams(params)
    nuevos.set(clave, valor)
    if (clave === 'sede') recordarSede(valor)
    setParams(nuevos, { replace: true })
  }

  return (
    <>
      <Titulo texto="Cartelera">Cartelera</Titulo>
      <Buscador alBuscar={(q) => navegar(`/buscar?q=${encodeURIComponent(q)}`)} />

      {sedes.carga.estado === 'error' ? (
        <ErrorConReintento error={sedes.carga.error} reintentar={sedes.reintentar} />
      ) : (
        <div className="barra-filtros">
          <div className="campo">
            <label htmlFor="sede">Sede</label>
            <select
              id="sede"
              value={sede?.id ?? ''}
              disabled={lista.length === 0}
              onChange={(e) => cambiar('sede', e.target.value)}
            >
              {lista.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.nombre} · {s.ciudad}
                </option>
              ))}
            </select>
          </div>
          <div className="seccion" role="group" aria-labelledby="titulo-dias">
            <span id="titulo-dias" className="solo-lectores">
              Día
            </span>
            <Desplazable className="chips">
              {dias.map((d, i) => (
                <button
                  key={d}
                  type="button"
                  className="chip"
                  aria-pressed={d === diaElegido}
                  onClick={() => cambiar('fecha', d)}
                >
                  {i === 0 ? `Hoy, ${diaDeFecha(d)}` : diaDeFecha(d)}
                </button>
              ))}
            </Desplazable>
          </div>
        </div>
      )}

      {(sedes.carga.estado === 'cargando' || cartelera.carga.estado === 'cargando') && sedes.carga.estado !== 'error' && (
        <Esqueleto etiqueta="Cargando la cartelera" />
      )}
      {cartelera.carga.estado === 'error' && (
        <ErrorConReintento error={cartelera.carga.error} reintentar={cartelera.reintentar} />
      )}
      {cartelera.carga.estado === 'listo' && sede && (
        cartelera.carga.datos.peliculas.length === 0 ? (
          <Vacio titulo={`No hay funciones a la venta en ${sede.nombre} el ${diaDeFecha(diaElegido)}`}>
            <p>Prueba con otro día u otra sede.</p>
            {dias[1] && (
              <button type="button" className="boton secundario" onClick={() => cambiar('fecha', dias[1]!)}>
                Ver {diaDeFecha(dias[1])}
              </button>
            )}
          </Vacio>
        ) : (
          <ul className="lista-peliculas" aria-label={`Películas en ${sede.nombre}`}>
            {cartelera.carga.datos.peliculas.map(({ pelicula, funciones }) => (
              <TarjetaPelicula key={pelicula.id} pelicula={pelicula} funciones={funciones} sede={sede.id} fecha={diaElegido} />
            ))}
          </ul>
        )
      )}
    </>
  )
}

function TarjetaPelicula({
  pelicula,
  funciones,
  sede,
  fecha,
}: {
  pelicula: PeliculaCorta
  funciones: FuncionResumen[]
  sede: string
  fecha: string
}) {
  const desde = menorMonto(funciones.map((f) => f.precio_desde))
  const enlace = `/pelicula/${pelicula.id}?sede=${sede}&fecha=${fecha}`
  return (
    <li className="tarjeta-pelicula">
      <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
      <div className="datos">
        <h2>
          <Link to={enlace}>{pelicula.titulo}</Link>
        </h2>
        <p className="meta">
          {pelicula.clasificacion} · {duracion(pelicula.duracion_min)}
        </p>
        <div className="chips envuelve" aria-label="Horarios">
          {funciones.map((f) => (
            <Link key={f.id} className="chip" to={`${enlace}&funcion=${f.id}`}>
              {hora(f.inicia_en)}
              <small>{f.formato}</small>
            </Link>
          ))}
        </div>
        {desde && <p className="precio">Desde {soles(desde)}</p>}
      </div>
    </li>
  )
}
