// Resultados de búsqueda por título, tolerante a errores de tipeo (E07 §4).
import { Link, useNavigate, useSearchParams } from 'react-router'

import { api } from '../../api/cliente'
import { useDatos } from '../../componentes/datos'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { Buscador } from '../../componentes/Buscador'
import { capitalizar, duracion } from '../../componentes/formatos'
import { Poster } from '../../componentes/Poster'
import { Titulo } from '../../componentes/Titulo'

export function Busqueda() {
  const [params] = useSearchParams()
  const navegar = useNavigate()
  const q = params.get('q')?.trim() ?? ''
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/peliculas', { consulta: { q }, senal }), [q])

  return (
    <>
      <Titulo texto={q ? `Resultados para ${q}` : 'Buscar película'}>{q ? `Resultados para "${q}"` : 'Buscar película'}</Titulo>
      <Buscador key={q} inicial={q} alBuscar={(nueva) => navegar(`/buscar?q=${encodeURIComponent(nueva)}`)} />
      {carga.estado === 'cargando' && <Esqueleto etiqueta="Buscando" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <Vacio titulo={`No encontramos "${q}"`}>
            <p>Revisa cómo lo escribiste o mira toda la cartelera.</p>
            <Link to="/" className="boton secundario">
              Ver toda la cartelera
            </Link>
          </Vacio>
        ) : (
          <ul className="lista-peliculas" aria-label="Películas encontradas">
            {carga.datos.items.map((p) => (
              <li key={p.id} className="tarjeta-pelicula">
                <Poster url={p.poster_url} titulo={p.titulo} />
                <div className="datos">
                  <h2>
                    <Link to={`/pelicula/${p.id}`}>{p.titulo}</Link>
                  </h2>
                  <p className="meta">
                    {p.clasificacion} · {duracion(p.duracion_min)}
                    {p.generos.length > 0 && ` · ${p.generos.map(capitalizar).join(', ')}`}
                  </p>
                  <p>{p.sinopsis}</p>
                </div>
              </li>
            ))}
          </ul>
        ))}
    </>
  )
}
