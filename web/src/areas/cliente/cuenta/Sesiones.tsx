// Mi cuenta → Sesiones (E12 §3; RF-CLI-19; E07 §3). Lista las sesiones abiertas y cierra las de
// otros dispositivos. La actual no se cierra aquí: para eso está "Salir" del encabezado.
import { useState } from 'react'

import { api } from '../../../api/cliente'
import type { SesionAbierta } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { ExigeSesion } from '../../../componentes/ExigeSesion'
import { diaYHora } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { nombreDispositivo, ordenarSesiones } from './logica'
import { NavCuenta } from './NavCuenta'

const OPERACIONES = ['GET /api/v1/yo/sesiones', 'DELETE /api/v1/yo/sesiones/{sesion_id}'] as const

export function Sesiones() {
  return (
    <ExigeSesion operaciones={OPERACIONES}>
      <MisSesiones />
    </ExigeSesion>
  )
}

function MisSesiones() {
  const { carga, reintentar } = useDatos((senal) => api.get('/api/v1/yo/sesiones', { senal }), [])
  const accion = useAccion()
  const [porCerrar, setPorCerrar] = useState<SesionAbierta | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)

  async function cerrar() {
    if (!porCerrar) return
    const s = porCerrar
    setPorCerrar(null)
    setHecho(null)
    const r = await accion.ejecutar(() => api.delete('/api/v1/yo/sesiones/{sesion_id}', { ruta: { sesion_id: s.id } }))
    if (r.ok) {
      setHecho(`Cerraste la sesión de ${nombreDispositivo(s.dispositivo)}. Ese dispositivo tendrá que ingresar de nuevo.`)
      reintentar()
    }
  }

  return (
    <>
      <Titulo texto="Sesiones">Mi cuenta</Titulo>
      <NavCuenta />
      <section className="bloque-cuenta" aria-labelledby="titulo-sesiones">
        <h2 id="titulo-sesiones">Sesiones abiertas</h2>
        <p className="meta">
          Estos son los dispositivos donde ingresaste. Si no reconoces alguno, ciérralo: tendrá que volver a ingresar con un
          código.
        </p>
        <div role="status" aria-live="polite">
          {hecho && <p className="alerta info">{hecho}</p>}
        </div>
        {accion.error !== null && (
          <p className="alerta error" role="alert">
            {mensajeDeError(accion.error)}
          </p>
        )}
        {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando tus sesiones" />}
        {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
        {carga.estado === 'listo' &&
          (carga.datos.items.length === 0 ? (
            // No debería pasar (esta misma pantalla usa una sesión), pero nunca un callejón sin salida.
            <p>No encontramos sesiones abiertas. Vuelve a ingresar si algo no se ve bien.</p>
          ) : (
            <ul className="sesiones-cuenta" aria-label="Tus sesiones">
              {ordenarSesiones(carga.datos.items).map((s) => (
                <li key={s.id} className="sesion-cuenta">
                  <div>
                    <strong>{nombreDispositivo(s.dispositivo)}</strong>
                    <span className="meta">
                      Ingresó el {diaYHora(s.creado_en)} · último uso el {diaYHora(s.ultimo_uso_en)}
                    </span>
                  </div>
                  {s.actual ? (
                    <span className="esta-cuenta">Este dispositivo</span>
                  ) : (
                    <button
                      type="button"
                      className="boton secundario"
                      disabled={accion.ocupado}
                      aria-label={`Cerrar sesión, ${nombreDispositivo(s.dispositivo)}`}
                      onClick={() => setPorCerrar(s)}
                    >
                      Cerrar sesión
                    </button>
                  )}
                </li>
              ))}
            </ul>
          ))}
      </section>
      <Confirmar
        abierto={porCerrar !== null}
        titulo="¿Cerrar esta sesión?"
        textoConfirmar="Sí, cerrar sesión"
        textoVolver="No, dejarla abierta"
        ocupado={accion.ocupado}
        alConfirmar={() => void cerrar()}
        alCerrar={() => setPorCerrar(null)}
      >
        <p>
          {porCerrar ? nombreDispositivo(porCerrar.dispositivo) : ''} tendrá que ingresar de nuevo con un código o una llave
          de acceso. Tus entradas y compras no cambian.
        </p>
      </Confirmar>
    </>
  )
}
