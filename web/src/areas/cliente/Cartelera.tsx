// Cartelera y búsqueda (E12 §3, RF-CLI-01): sede, día y películas con sus horarios.
// Además de la lista, la pantalla abre con una película destacada, las cifras del día y las funciones
// que empiezan pronto, para que quien llega vea de un vistazo qué hay. Todo sale de la misma
// respuesta de `/cartelera`: no se piden datos extra ni se calcula nada de la venta.
import './cartelera.css'

import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { api } from '../../api/cliente'
import type { FuncionResumen, PeliculaCorta, Sede } from '../../api/tipos'
import { useDatos } from '../../componentes/datos'
import { ErrorConReintento, Vacio } from '../../componentes/Estados'
import { diaDeFecha, duracion, fechaLima, hora, idioma, menorMonto, proximosDias, soles } from '../../componentes/formatos'
import { Buscador } from '../../componentes/Buscador'
import { Poster } from '../../componentes/Poster'
import { Titulo } from '../../componentes/Titulo'
import { recordarSede, sedeRecordada } from './sede'
import { Desplazable } from '../../componentes/Desplazable'
import { avisoDeButacas, faltaPara, nivelDeButacas, ocupacion, proximas } from './funciones'

type EnCartelera = { pelicula: PeliculaCorta; funciones: FuncionResumen[] }

/** Hora del navegador que avanza cada minuto: solo para los avisos "empieza en…". */
function useAhora(): Date {
  const [ahora, setAhora] = useState(() => new Date())
  useEffect(() => {
    const id = window.setInterval(() => setAhora(new Date()), 60_000)
    return () => window.clearInterval(id)
  }, [])
  return ahora
}

export function Cartelera() {
  const [params, setParams] = useSearchParams()
  const navegar = useNavigate()
  const ahora = useAhora()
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
  const dias = proximosDias(ahora, 7)
  const diaElegido = fecha ?? (cartelera.carga.estado === 'listo' ? cartelera.carga.datos.fecha : fechaLima(ahora))
  const esHoy = diaElegido === dias[0]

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
        <EsqueletoCartelera />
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
          <ContenidoDelDia
            peliculas={cartelera.carga.datos.peliculas}
            sede={sede}
            dia={diaElegido}
            esHoy={esHoy}
            ahora={ahora}
          />
        )
      )}

      {sede && <PieDeCartelera sede={sede} />}
    </>
  )
}

/** Mientras carga: la silueta de lo que viene (destacada y tarjetas), sin ruedas. */
function EsqueletoCartelera() {
  return (
    <div role="status" aria-live="polite" className="cartelera-esqueleto">
      <span className="solo-lectores">Cargando la cartelera…</span>
      <div className="esqueleto cartelera-esqueleto-destacada" aria-hidden="true" />
      <div className="cartelera-esqueleto-tarjetas" aria-hidden="true">
        <div className="esqueleto" />
        <div className="esqueleto" />
        <div className="esqueleto" />
        <div className="esqueleto" />
      </div>
    </div>
  )
}

function ContenidoDelDia({
  peliculas,
  sede,
  dia,
  esHoy,
  ahora,
}: {
  peliculas: EnCartelera[]
  sede: Sede
  dia: string
  esHoy: boolean
  ahora: Date
}) {
  const [filtro, setFiltro] = useState<string | null>(null)
  const todas = peliculas.flatMap((p) => p.funciones)
  const opciones = opcionesDeFiltro(todas)
  // Si el filtro elegido ya no existe (otro día, otra sede), se muestran todas.
  const activo = filtro && opciones.some((o) => o.clave === filtro) ? filtro : null
  const visibles = activo
    ? peliculas
        .map((p) => ({ ...p, funciones: p.funciones.filter((f) => coincide(f, activo)) }))
        .filter((p) => p.funciones.length > 0)
    : peliculas

  const destacada = elegirDestacada(peliculas, ahora)
  const enlaceDe = (id: string) => `/pelicula/${id}?sede=${sede.id}&fecha=${dia}`

  return (
    <>
      {destacada && (
        <Destacada
          pelicula={destacada.pelicula}
          funciones={destacada.funciones}
          sede={sede}
          dia={dia}
          esHoy={esHoy}
          ahora={ahora}
          enlace={enlaceDe(destacada.pelicula.id)}
        />
      )}

      <Cifras peliculas={peliculas} funciones={todas} />

      <Pronto funciones={todas} dia={dia} esHoy={esHoy} ahora={ahora} enlaceDe={enlaceDe} />

      <section className="seccion" aria-labelledby="titulo-todas">
        <div className="cartelera-cabeza-seccion">
          <h2 id="titulo-todas">Todas las películas</h2>
          <p className="meta">
            {visibles.length === 1 ? '1 película' : `${visibles.length} películas`} el {diaDeFecha(dia)}
          </p>
        </div>
        {opciones.length > 1 && (
          <div role="group" aria-label="Filtrar por formato e idioma" className="chips envuelve cartelera-filtro">
            <button type="button" className="chip" aria-pressed={activo === null} onClick={() => setFiltro(null)}>
              Todas
            </button>
            {opciones.map((o) => (
              <button
                key={o.clave}
                type="button"
                className="chip"
                aria-pressed={activo === o.clave}
                onClick={() => setFiltro(o.clave)}
              >
                {o.texto}
              </button>
            ))}
          </div>
        )}
        <ul className="lista-peliculas cartelera-lista" aria-label={`Películas en ${sede.nombre}`}>
          {visibles.map(({ pelicula, funciones }) => (
            <TarjetaPelicula
              key={pelicula.id}
              pelicula={pelicula}
              funciones={funciones}
              enlace={enlaceDe(pelicula.id)}
            />
          ))}
        </ul>
      </section>
    </>
  )
}

// --- Destacada ------------------------------------------------------------------------------------

/** La película con más funciones por delante ese día (la que más opciones da). */
function elegirDestacada(peliculas: EnCartelera[], ahora: Date): EnCartelera | undefined {
  let mejor: EnCartelera | undefined
  let puntaje = -1
  for (const p of peliculas) {
    const n = proximas(p.funciones, ahora).length || p.funciones.length / 100
    if (n > puntaje) {
      mejor = p
      puntaje = n
    }
  }
  return mejor
}

function Destacada({
  pelicula,
  funciones,
  sede,
  dia,
  esHoy,
  ahora,
  enlace,
}: {
  pelicula: PeliculaCorta
  funciones: FuncionResumen[]
  sede: Sede
  dia: string
  esHoy: boolean
  ahora: Date
  enlace: string
}) {
  const siguiente = proximas(funciones, ahora)[0]
  const falta = siguiente && esHoy ? faltaPara(siguiente.inicia_en, ahora) : null
  const desde = menorMonto(funciones.map((f) => f.precio_desde))
  return (
    <section className="cartelera-destacada" aria-labelledby="titulo-destacada">
      {pelicula.poster_url && (
        <div className="cartelera-destacada-fondo" aria-hidden="true">
          <img src={pelicula.poster_url} alt="" />
        </div>
      )}
      <div className="cartelera-destacada-poster">
        <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
      </div>
      <div className="cartelera-destacada-cabeza">
        <p className="cartelera-sobretitulo">
          <span className="cartelera-punto" aria-hidden="true" />
          {esHoy ? `Destacada hoy en ${sede.nombre}` : `Destacada el ${diaDeFecha(dia)} en ${sede.nombre}`}
        </p>
        <h2 id="titulo-destacada">{pelicula.titulo}</h2>
        <p className="cartelera-destacada-meta">
          <span className="cartelera-sello">{pelicula.clasificacion}</span>
          {duracion(pelicula.duracion_min)} · {funciones.length === 1 ? '1 función' : `${funciones.length} funciones`}
        </p>
      </div>
      <div className="cartelera-destacada-cuerpo">
        {siguiente && (
          <p className="cartelera-destacada-siguiente">
            Próxima función: <strong>{hora(siguiente.inicia_en)}</strong> · Sala {siguiente.sala.numero} · {siguiente.formato}
            {falta && <span className="cartelera-falta">{falta}</span>}
          </p>
        )}
        <div className="cartelera-destacada-acciones">
          <Link to={enlace} className="boton secundario">
            Ver horarios
          </Link>
          {desde && <span className="cartelera-destacada-precio">Desde {soles(desde)}</span>}
        </div>
      </div>
    </section>
  )
}

// --- Cifras del día --------------------------------------------------------------------------------

function Cifras({ peliculas, funciones }: { peliculas: EnCartelera[]; funciones: FuncionResumen[] }) {
  const desde = menorMonto(funciones.map((f) => f.precio_desde))
  const libres = funciones.reduce((suma, f) => suma + Math.max(0, f.disponibilidad.libres), 0)
  const formatos = new Set(funciones.map((f) => f.formato)).size
  const cifras: { valor: string; texto: string }[] = [
    { valor: String(peliculas.length), texto: peliculas.length === 1 ? 'película' : 'películas' },
    { valor: String(funciones.length), texto: funciones.length === 1 ? 'función' : 'funciones' },
    { valor: libres.toLocaleString('es-PE'), texto: libres === 1 ? 'butaca libre' : 'butacas libres' },
  ]
  if (desde) cifras.push({ valor: soles(desde), texto: 'precio más bajo' })
  else cifras.push({ valor: String(formatos), texto: formatos === 1 ? 'formato' : 'formatos' })
  return (
    <ul className="cartelera-cifras" aria-label="El día en cifras">
      {cifras.map((c) => (
        <li key={c.texto}>
          <strong>{c.valor}</strong>
          <span>{c.texto}</span>
        </li>
      ))}
    </ul>
  )
}

// --- Empiezan pronto -------------------------------------------------------------------------------

const MAX_PRONTO = 8

function Pronto({
  funciones,
  dia,
  esHoy,
  ahora,
  enlaceDe,
}: {
  funciones: FuncionResumen[]
  dia: string
  esHoy: boolean
  ahora: Date
  enlaceDe: (peliculaId: string) => string
}) {
  // Hoy: lo que aún no empieza. Otro día: las primeras del día.
  const lista = (esHoy ? proximas(funciones, ahora) : [...funciones].sort((a, b) => a.inicia_en.localeCompare(b.inicia_en)))
    .filter((f) => nivelDeButacas(f.disponibilidad) !== 'agotada')
    .slice(0, MAX_PRONTO)
  if (lista.length === 0) return null
  const titulo = esHoy ? 'Empiezan pronto' : `Primeras funciones del ${diaDeFecha(dia)}`
  return (
    <section className="seccion" aria-labelledby="titulo-pronto">
      <h2 id="titulo-pronto">{titulo}</h2>
      <Desplazable className="cartelera-carril" role="list">
        {lista.map((f) => {
          const falta = esHoy ? faltaPara(f.inicia_en, ahora) : null
          const aviso = avisoDeButacas(f.disponibilidad)
          return (
            <div role="listitem" key={f.id} className="cartelera-pronto">
              <Link to={`${enlaceDe(f.pelicula.id)}&funcion=${f.id}`} className="cartelera-pronto-enlace">
                <span className="cartelera-pronto-poster" aria-hidden="true">
                  {f.pelicula.poster_url && <img src={f.pelicula.poster_url} alt="" loading="lazy" />}
                </span>
                <span className="cartelera-pronto-datos">
                  <strong className="cartelera-pronto-hora">{hora(f.inicia_en)}</strong>
                  <span className="cartelera-pronto-titulo">{f.pelicula.titulo}</span>
                  <span className="cartelera-pronto-meta">
                    Sala {f.sala.numero} · {f.formato} · {idioma(f.idioma)}
                  </span>
                  {(falta || aviso) && (
                    <span className={`cartelera-pronto-aviso${aviso ? ' pocas' : ''}`}>{aviso ?? falta}</span>
                  )}
                </span>
              </Link>
            </div>
          )
        })}
      </Desplazable>
    </section>
  )
}

// --- Filtro ---------------------------------------------------------------------------------------

type Opcion = { clave: string; texto: string }

function opcionesDeFiltro(funciones: FuncionResumen[]): Opcion[] {
  const formatos = [...new Set(funciones.map((f) => f.formato))].sort()
  const idiomas = [...new Set(funciones.map((f) => f.idioma))].sort()
  return [
    ...formatos.map((f) => ({ clave: `formato:${f}`, texto: f })),
    // Un solo idioma no filtra nada: no se ofrece.
    ...(idiomas.length > 1 ? idiomas.map((i) => ({ clave: `idioma:${i}`, texto: idioma(i) })) : []),
  ]
}

function coincide(f: FuncionResumen, clave: string): boolean {
  const [tipo, valor] = clave.split(':', 2)
  return tipo === 'formato' ? f.formato === valor : f.idioma === valor
}

// --- Tarjeta --------------------------------------------------------------------------------------

function TarjetaPelicula({
  pelicula,
  funciones,
  enlace,
}: {
  pelicula: PeliculaCorta
  funciones: FuncionResumen[]
  enlace: string
}) {
  const desde = menorMonto(funciones.map((f) => f.precio_desde))
  const etiquetas = [
    ...new Set([...funciones.map((f) => f.formato).sort(), ...funciones.map((f) => idioma(f.idioma)).sort()]),
  ]
  return (
    <li className="tarjeta-pelicula cartelera-tarjeta">
      {/* El póster también lleva a la ficha, pero fuera del orden del foco: el título ya es el enlace. */}
      <Link to={enlace} tabIndex={-1} aria-hidden="true" className="cartelera-tarjeta-poster">
        <Poster url={pelicula.poster_url} titulo={pelicula.titulo} />
      </Link>
      <div className="datos">
        <h2>
          <Link to={enlace}>{pelicula.titulo}</Link>
        </h2>
        <p className="meta cartelera-tarjeta-meta">
          <span className="cartelera-sello claro">{pelicula.clasificacion}</span>
          {duracion(pelicula.duracion_min)}
        </p>
        <ul className="cartelera-etiquetas" aria-label="Formatos e idiomas">
          {etiquetas.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
        {desde && <p className="precio">Desde {soles(desde)}</p>}
      </div>
      {/* Fuera de `.datos`: en el celular los horarios usan todo el ancho de la tarjeta. */}
      <div className="chips envuelve cartelera-horas" aria-label="Horarios">
          {funciones.map((f) => {
            const nivel = nivelDeButacas(f.disponibilidad)
            return (
              <Link
                key={f.id}
                className="chip cartelera-hora"
                data-nivel={nivel}
                to={`${enlace}&funcion=${f.id}`}
                style={{ '--ocupado': ocupacion(f.disponibilidad) } as React.CSSProperties}
              >
                {hora(f.inicia_en)}
                <small>{f.formato}</small>
                {nivel === 'pocas' && <small className="cartelera-hora-aviso">Últimas</small>}
                {nivel === 'agotada' && <small className="cartelera-hora-aviso">Agotada</small>}
              </Link>
            )
          })}
      </div>
    </li>
  )
}

// --- Pie: la sede y lo que Kuntur garantiza ---------------------------------------------------------

function PieDeCartelera({ sede }: { sede: Sede }) {
  return (
    <section className="cartelera-pie" aria-labelledby="titulo-garantias">
      <div className="cartelera-sede">
        <p className="cartelera-sobretitulo oscuro">Estás viendo</p>
        <h2>Kuntur {sede.nombre}</h2>
        <p>{sede.direccion}</p>
        <p className="meta">{sede.ciudad}</p>
      </div>
      <div className="cartelera-garantias">
        <h2 id="titulo-garantias" className="solo-lectores">
          Lo que te garantizamos
        </h2>
        <ul>
          <li>
            <IconoButaca />
            <div>
              <strong>Tu butaca es solo tuya</strong>
              <span>Mientras pagas, nadie más puede tomarla.</span>
            </div>
          </li>
          <li>
            <IconoMoneda />
            <div>
              <strong>Un solo cobro</strong>
              <span>Si la red falla y lo intentas de nuevo, no te cobramos dos veces.</span>
            </div>
          </li>
          <li>
            <IconoSinSenal />
            <div>
              <strong>Entras sin internet</strong>
              <span>Tu entrada vive en tu teléfono; la puerta la valida aunque no haya señal.</span>
            </div>
          </li>
        </ul>
      </div>
    </section>
  )
}

function IconoButaca() {
  return (
    <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false" className="cartelera-icono">
      <path d="M6 11V6a3 3 0 0 1 3-3h6a3 3 0 0 1 3 3v5M4 11h16v5H4zM6 16v4M18 16v4" />
    </svg>
  )
}

function IconoMoneda() {
  return (
    <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false" className="cartelera-icono">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M8.5 12.5l2.4 2.4 4.6-5.3" />
    </svg>
  )
}

function IconoSinSenal() {
  return (
    <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false" className="cartelera-icono">
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <path d="M8 8h3v3H8zM13 13h3v3h-3zM13 8h3M8 16h3" />
    </svg>
  )
}
