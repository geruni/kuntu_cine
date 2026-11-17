// Mis entradas (RF-CLI-11, RF-CLI-12, E12 §7). Muestra primero lo guardado en el dispositivo y
// luego lo actualiza con `GET /yo/entradas`. Sin conexión, la sesión no se puede confirmar, pero
// las entradas guardadas y su QR (dibujado aquí) siguen disponibles.
import '../compra/compra.css'

import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router'

import { api, SinConexion } from '../../../api/cliente'
import type { Entrada } from '../../../api/tipos'
import { useSesion } from '../../../componentes/contextoSesion'
import { mensajeDeError } from '../../../componentes/errores'
import { Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { guardarEntradas, leerEntradas } from '../../../sin_conexion/entradas'
import { ordenarEntradas } from './orden'
import { AccionesReventa } from '../reventa/Revender'
import { TarjetaEntrada } from './TarjetaEntrada'

type Origen = 'cargando' | 'servidor' | 'guardadas'

export function MisEntradas() {
  const { cuenta, cargando, sinConexion } = useSesion()
  const ubicacion = useLocation()
  if (cargando) return <Esqueleto filas={2} etiqueta="Cargando tus entradas" />
  if (!cuenta && !sinConexion) {
    return <Navigate to={`/ingresar?volver=${encodeURIComponent(ubicacion.pathname)}`} replace />
  }
  return <Lista cuentaId={cuenta?.id ?? null} />
}

function Lista({ cuentaId }: { cuentaId: string | null }) {
  const [entradas, setEntradas] = useState<Entrada[] | null>(null)
  const [actualizadoEn, setActualizadoEn] = useState<string | null>(null)
  const [origen, setOrigen] = useState<Origen>('cargando')
  const [error, setError] = useState<unknown>(null)
  // Para separar próximas y pasadas basta la hora de cuando se abrió la pantalla.
  const [ahoraMs] = useState(() => Date.now())
  // Tras publicar o retirar una oferta se vuelve a pedir la lista al servidor (sin pasar por la
  // copia guardada, que podría tener el QR de antes).
  const [vuelta, setVuelta] = useState(0)

  useEffect(() => {
    let vigente = true
    const control = new AbortController()
    void (async () => {
      const guardadas = await leerEntradas()
      if (!vigente) return
      if (vuelta === 0 && (guardadas.entradas.length > 0 || guardadas.actualizadoEn)) {
        setEntradas(guardadas.entradas)
        setActualizadoEn(guardadas.actualizadoEn)
      }
      // Sin red (o sin sesión confirmada) no se pregunta: el service worker respondería con su
      // caché y la pantalla creería que está al día.
      if (!navigator.onLine || cuentaId === null) {
        setOrigen('guardadas')
        if (guardadas.entradas.length === 0) setEntradas([])
        return
      }
      try {
        const r = await api.get('/api/v1/yo/entradas', { senal: control.signal })
        if (!vigente) return
        const ahora = new Date().toISOString()
        setEntradas(r.items)
        setActualizadoEn(ahora)
        setOrigen('servidor')
        await guardarEntradas(r.items, ahora).catch(() => undefined)
      } catch (e) {
        if (!vigente || (e instanceof DOMException && e.name === 'AbortError')) return
        setOrigen('guardadas')
        if (!(e instanceof SinConexion)) setError(e)
        if (vuelta > 0) setEntradas(guardadas.entradas)
        else if (guardadas.entradas.length === 0) setEntradas([])
      }
    })()
    const alPerderRed = () => setOrigen((o) => (o === 'servidor' ? 'guardadas' : o))
    window.addEventListener('offline', alPerderRed)
    return () => {
      vigente = false
      control.abort()
      window.removeEventListener('offline', alPerderRed)
    }
  }, [cuentaId, vuelta])

  const sinRed = origen === 'guardadas' && !error
  // Solo con datos del servidor: sin conexión no se ofrece revender ni retirar.
  const acciones = (e: Entrada) =>
    origen === 'servidor' ? <AccionesReventa entrada={e} alCambiar={() => setVuelta((v) => v + 1)} /> : null
  const { proximas, anteriores } = ordenarEntradas(entradas ?? [], ahoraMs)

  return (
    <>
      <Titulo texto="Mis entradas">Mis entradas</Titulo>
      {sinRed && (
        <div className="franja sin-red" role="status">
          Sin conexión: mostrando tus entradas guardadas
          {actualizadoEn ? ` (actualizadas el ${diaYHora(actualizadoEn)})` : ''}.
        </div>
      )}
      {error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(error)} Mientras tanto, te mostramos las entradas guardadas en este dispositivo.</p>
        </div>
      )}
      {entradas === null ? (
        <Esqueleto filas={2} etiqueta="Cargando tus entradas" />
      ) : entradas.length === 0 ? (
        <Vacio titulo={sinRed ? 'No hay entradas guardadas en este dispositivo' : 'Aún no tienes entradas'}>
          <Link to="/" className="boton">
            Ver la cartelera
          </Link>
        </Vacio>
      ) : (
        <>
          <section className="seccion" aria-labelledby="titulo-proximas">
            <h2 id="titulo-proximas">Próximas funciones</h2>
            {proximas.length === 0 ? (
              <p className="meta">No tienes entradas para funciones próximas.</p>
            ) : (
              proximas.map((e) => (
                <TarjetaEntrada key={e.id} entrada={e} sinConexion={sinRed} conEnlace>
                  {acciones(e)}
                </TarjetaEntrada>
              ))
            )}
          </section>
          {anteriores.length > 0 && (
            <details className="seccion">
              <summary>Funciones pasadas y entradas sin uso ({anteriores.length})</summary>
              {anteriores.map((e) => (
                <TarjetaEntrada key={e.id} entrada={e} sinConexion={sinRed} conEnlace />
              ))}
            </details>
          )}
        </>
      )}
      <p>
        <Link to="/compras">Historial de compras</Link> · <Link to="/reventas">Mis ofertas de reventa</Link>
      </p>
    </>
  )
}
