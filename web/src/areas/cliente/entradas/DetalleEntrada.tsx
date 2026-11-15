// Detalle de entrada con su QR (E12 §3). Primero la guardada en el dispositivo, así funciona
// sin conexión; con red, `GET /entradas/{id}` la actualiza y se vuelve a guardar.
import '../compra/compra.css'

import { useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useParams } from 'react-router'

import { api, ErrorApi, SinConexion } from '../../../api/cliente'
import type { Entrada } from '../../../api/tipos'
import { useSesion } from '../../../componentes/contextoSesion'
import { mensajeDeError } from '../../../componentes/errores'
import { Esqueleto, Vacio } from '../../../componentes/Estados'
import { Titulo } from '../../../componentes/Titulo'
import { agregarEntradas, leerEntradas } from '../../../sin_conexion/entradas'
import { TarjetaEntrada } from './TarjetaEntrada'

export function DetalleEntrada() {
  const { id = '' } = useParams()
  const { cuenta, cargando, sinConexion } = useSesion()
  const ubicacion = useLocation()
  if (cargando) return <Esqueleto filas={1} etiqueta="Cargando tu entrada" />
  if (!cuenta && !sinConexion) return <Navigate to={`/ingresar?volver=${encodeURIComponent(ubicacion.pathname)}`} replace />
  return <Detalle key={id} entradaId={id} conSesion={cuenta !== null} />
}

function Detalle({ entradaId, conSesion }: { entradaId: string; conSesion: boolean }) {
  const [entrada, setEntrada] = useState<Entrada | null | undefined>(undefined)
  const [guardada, setGuardada] = useState(false)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    let vigente = true
    const control = new AbortController()
    void (async () => {
      const previa = (await leerEntradas()).entradas.find((e) => e.id === entradaId) ?? null
      if (!vigente) return
      if (previa) {
        setEntrada(previa)
        setGuardada(true)
      }
      if (!navigator.onLine || !conSesion) {
        if (!previa) setEntrada(null)
        return
      }
      try {
        const e = await api.get('/api/v1/entradas/{entrada_id}', { ruta: { entrada_id: entradaId }, senal: control.signal })
        if (!vigente) return
        setEntrada(e)
        setGuardada(false)
        await agregarEntradas([e]).catch(() => undefined)
      } catch (e) {
        if (!vigente || (e instanceof DOMException && e.name === 'AbortError')) return
        if (!(e instanceof SinConexion)) setError(e)
        if (!previa) setEntrada(null)
      }
    })()
    return () => {
      vigente = false
      control.abort()
    }
  }, [entradaId, conSesion])

  const cabecera = (
    <>
      <p className="meta">
        <Link to="/entradas">‹ Mis entradas</Link>
      </p>
      <Titulo texto="Entrada">Tu entrada</Titulo>
    </>
  )
  if (entrada === undefined) {
    return (
      <>
        {cabecera}
        <Esqueleto filas={1} etiqueta="Cargando tu entrada" />
      </>
    )
  }
  return (
    <>
      {cabecera}
      {error !== null && (
        <div className="alerta error" role="alert">
          <p>{mensajeDeError(error)}</p>
        </div>
      )}
      {entrada ? (
        <TarjetaEntrada entrada={entrada} sinConexion={guardada} />
      ) : (
        <Vacio titulo={error instanceof ErrorApi ? 'No encontramos esta entrada' : 'Esta entrada no está guardada en este dispositivo'}>
          <Link to="/entradas" className="boton">
            Ver mis entradas
          </Link>
        </Vacio>
      )}
    </>
  )
}
