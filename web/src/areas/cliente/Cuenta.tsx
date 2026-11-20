// Mi cuenta: datos y llaves de acceso (E12 §3, RF-CLI-17). Sesiones y privacidad son sus propias
// pantallas (cuenta/Sesiones.tsx y cuenta/Privacidad.tsx, T-051), enlazadas desde NavCuenta.
import { useState } from 'react'

import { api } from '../../api/cliente'
import type { LlaveDeAcceso } from '../../api/tipos'
import { useSesion } from '../../componentes/contextoSesion'
import { useDatos } from '../../componentes/datos'
import { ErrorConReintento, Esqueleto } from '../../componentes/Estados'
import { mensajeDeError } from '../../componentes/errores'
import { ExigeSesion } from '../../componentes/ExigeSesion'
import { diaYHora } from '../../componentes/formatos'
import { admiteLlaves, crearLlave, nombreSugerido } from '../../componentes/llaves'
import { Titulo } from '../../componentes/Titulo'
import { NavCuenta } from './cuenta/NavCuenta'

const OPERACIONES = [
  'GET /api/v1/yo',
  'GET /api/v1/yo/passkeys',
  'POST /api/v1/autenticacion/passkeys/registro/opciones',
  'DELETE /api/v1/yo/passkeys/{passkey_id}',
] as const

export function Cuenta() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <MiCuenta />
    </ExigeSesion>
  )
}

function MiCuenta() {
  const { cuenta, recargar } = useSesion()
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/yo/passkeys', { senal }), [])
  const [aviso, setAviso] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [ocupado, setOcupado] = useState(false)
  const [porQuitar, setPorQuitar] = useState<string | null>(null)

  async function crear() {
    setOcupado(true)
    setError(null)
    setAviso(null)
    try {
      const llave = await crearLlave(nombreSugerido())
      setAviso(`Listo: creaste la llave "${llave.nombre}". La próxima vez podrás ingresar sin código.`)
      reintentar()
      await recargar()
    } catch (e) {
      setError(e)
    } finally {
      setOcupado(false)
    }
  }

  async function quitar(llave: LlaveDeAcceso) {
    setOcupado(true)
    setError(null)
    try {
      await api.delete('/api/v1/yo/passkeys/{passkey_id}', { ruta: { passkey_id: llave.id } })
      setAviso(`Quitaste la llave "${llave.nombre}". Puedes seguir ingresando con un código por correo.`)
      setPorQuitar(null)
      reintentar()
      await recargar()
    } catch (e) {
      setError(e)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <Titulo texto="Mi cuenta">Mi cuenta</Titulo>
      <NavCuenta />
      {cuenta && (
        <section className="resumen-funcion" aria-labelledby="titulo-datos">
          <h2 id="titulo-datos">Tus datos</h2>
          <dl>
            <dt>Nombre</dt>
            <dd>{cuenta.nombre}</dd>
            <dt>Correo</dt>
            <dd>{cuenta.correo}</dd>
          </dl>
        </section>
      )}

      <section className="seccion" aria-labelledby="titulo-llaves">
        <h2 id="titulo-llaves">Llaves de acceso</h2>
        <p className="meta">
          Con una llave de acceso ingresas con la huella, el rostro o el bloqueo de pantalla de tu dispositivo, sin
          esperar un código. El código por correo sigue funcionando siempre.
        </p>
        {aviso && (
          <div className="alerta info" role="status">
            {aviso}
          </div>
        )}
        {error !== null && (
          <div className="alerta error" role="alert">
            {mensajeDeError(error)}
          </div>
        )}
        {carga.estado === 'cargando' && <Esqueleto filas={1} etiqueta="Cargando tus llaves" />}
        {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
        {carga.estado === 'listo' &&
          (carga.datos.items.length === 0 ? (
            <p>Todavía no tienes llaves de acceso.</p>
          ) : (
            <ul className="lista-peliculas" aria-label="Tus llaves de acceso">
              {carga.datos.items.map((llave) => (
                <li key={llave.id} className="resumen-funcion">
                  <strong>{llave.nombre}</strong>
                  <span className="meta">
                    Creada el {diaYHora(llave.creado_en)} ·{' '}
                    {llave.ultimo_uso_en ? `último uso el ${diaYHora(llave.ultimo_uso_en)}` : 'todavía sin usar'}
                  </span>
                  {porQuitar === llave.id ? (
                    <div className="chips envuelve" role="group" aria-label={`Confirmar quitar ${llave.nombre}`}>
                      <span>¿Quitar esta llave? Ya no podrás ingresar con ella.</span>
                      <button type="button" className="boton" disabled={ocupado} onClick={() => void quitar(llave)}>
                        Sí, quitar
                      </button>
                      <button type="button" className="boton secundario" onClick={() => setPorQuitar(null)}>
                        No, conservarla
                      </button>
                    </div>
                  ) : (
                    <button type="button" className="boton-enlace" onClick={() => setPorQuitar(llave.id)}>
                      Quitar llave
                    </button>
                  )}
                </li>
              ))}
            </ul>
          ))}
        {admiteLlaves() ? (
          <button type="button" className="boton" disabled={ocupado} onClick={() => void crear()}>
            {ocupado ? 'Esperando a tu dispositivo…' : 'Crear llave de acceso'}
          </button>
        ) : (
          <p className="meta">Este navegador no admite llaves de acceso.</p>
        )}
      </section>
    </>
  )
}
