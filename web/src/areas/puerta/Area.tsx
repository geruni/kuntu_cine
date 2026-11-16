// Área `puerta` (E03 §10, E12 §3 y §8): ingresar (el ingreso compartido del personal), registrar el
// lector, elegir funciones y el lector. Esta parte es liviana y se dibuja enseguida; el lector
// (cámara, jsQR y la firma) va en su propio trozo, que se pide apenas abre el área para tenerlo
// listo sin red. El service worker precarga los dos (E12 §7).
import { useCallback, useEffect, useState, type ComponentType, type ReactNode } from 'react'

import type { Cuenta, Dispositivo } from '../../api/tipos'
import { useSesion } from '../../componentes/contextoSesion'
import { Esqueleto } from '../../componentes/Estados'
import { AccesoPersonal } from '../../componentes/personal/AccesoPersonal'
import { MarcoPersonal } from '../../componentes/personal/Marco'
import { Titulo } from '../../componentes/Titulo'
import { contarPendientes, leer, type Guardado, type SesionLector } from './almacen'
import { Funciones } from './Funciones'
import type { PropiedadesLector } from './Lector'
import { Registro } from './Registro'
import './puerta.css'

const cargarLector = () => import('./Lector')

export function Area() {
  const { salir } = useSesion()
  const [salida, setSalida] = useState<number | null>(null)

  // RF-SUP-02: borrar pendientes sin enviar descuadra el aforo. Se pregunta antes.
  const alSalir = useCallback(() => {
    void contarPendientes().then((n) => (n > 0 ? setSalida(n) : void salir()))
  }, [salir])

  return (
    <MarcoPersonal area="Puerta" alSalir={alSalir}>
      {salida !== null && (
        <div className="aviso-salida" role="alertdialog" aria-labelledby="aviso-salida-titulo" aria-describedby="aviso-salida-texto">
          <h2 id="aviso-salida-titulo">Hay validaciones sin enviar</h2>
          <p id="aviso-salida-texto">
            Este lector tiene {salida === 1 ? '1 validación' : `${salida} validaciones`} que el servidor todavía no recibió.
            Si sales ahora se borran del dispositivo y el aforo de la sala quedará incompleto. Espera a tener conexión o
            avisa al supervisor.
          </p>
          <div className="acciones-aviso">
            <button type="button" className="boton" autoFocus onClick={() => setSalida(null)}>
              Quedarme y enviarlas
            </button>
            <button
              type="button"
              className="boton secundario"
              onClick={() => {
                setSalida(null)
                void salir()
              }}
            >
              Salir y borrarlas
            </button>
          </div>
        </div>
      )}
      <AccesoPuerta>
        <Puerta />
      </AccesoPuerta>
    </MarcoPersonal>
  )
}

/**
 * E12 §7: el lector funciona sin red con la sesión ya iniciada. Si la página se abrió sin red, la
 * sesión no se puede confirmar (hay cookie, pero `GET /yo` no respondió): se deja pasar al lector
 * que ya estaba funcionando en este dispositivo; registrar y elegir funciones piden red.
 */
function AccesoPuerta({ children }: { children: ReactNode }) {
  const { cuenta, sinConexion } = useSesion()
  if (!cuenta && sinConexion) return children
  return <AccesoPersonal area="Puerta">{children}</AccesoPersonal>
}

type Vista =
  | { v: 'cargando' }
  | { v: 'sin-almacen' }
  | { v: 'registro' }
  | { v: 'otra-sede'; dispositivo: Dispositivo }
  | { v: 'funciones'; dispositivo: Dispositivo }
  | { v: 'lector'; dispositivo: Dispositivo; guardado: Guardado & { sesion: SesionLector }; Lector: ComponentType<PropiedadesLector> }
  | { v: 'sin-red' }

async function vistaInicial(cuenta: Cuenta | null): Promise<Vista> {
  let guardado: Guardado
  try {
    guardado = await leer()
  } catch {
    return { v: 'sin-almacen' }
  }
  const d = guardado.dispositivo
  if (!d) return cuenta ? { v: 'registro' } : { v: 'sin-red' }
  // La sede es la del dispositivo registrado; si la sesión es de otra sede, no sirve aquí.
  if (cuenta?.sede_id && cuenta.sede_id !== d.sede_id) return { v: 'otra-sede', dispositivo: d }
  const sesion = guardado.sesion
  if (sesion && sesion.activas.length > 0) {
    const { Lector } = await cargarLector()
    return { v: 'lector', dispositivo: d, guardado: { ...guardado, sesion }, Lector }
  }
  return cuenta ? { v: 'funciones', dispositivo: d } : { v: 'sin-red' }
}

function Puerta() {
  const { cuenta } = useSesion()
  const [vista, setVista] = useState<Vista>({ v: 'cargando' })

  const recargar = useCallback(() => {
    void vistaInicial(cuenta).then(setVista)
    // Solo cuando cambia la persona, no en cada renovación de la cuenta.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cuenta?.id])

  useEffect(() => {
    // El lector se pide ya: cuando se pulse "Empezar" (o se corte la red) estará cargado.
    void cargarLector().catch(() => undefined)
    recargar()
  }, [recargar])

  switch (vista.v) {
    case 'cargando':
      return <Esqueleto filas={2} etiqueta="Preparando el lector" />
    case 'sin-almacen':
      return (
        <div className="seccion">
          <Titulo texto="Puerta">El lector no puede guardar datos</Titulo>
          <p>
            Este navegador no deja guardar datos en el dispositivo (por ejemplo, en una ventana privada). Sin eso, el
            lector no puede validar sin conexión. Ábrelo en una ventana normal.
          </p>
        </div>
      )
    case 'sin-red':
      return (
        <div className="seccion">
          <Titulo texto="Puerta">Sin conexión</Titulo>
          <p>Para registrar el lector y elegir las funciones hace falta conexión. Vuelve a intentarlo cuando haya red.</p>
          <p>
            <button type="button" className="boton" onClick={recargar}>
              Reintentar
            </button>
          </p>
        </div>
      )
    case 'registro':
      return <Registro alRegistrar={(dispositivo) => setVista({ v: 'funciones', dispositivo })} />
    case 'otra-sede':
      return (
        <div className="seccion">
          <Titulo texto="Puerta">Este lector es de otra sede</Titulo>
          <p>
            Este dispositivo quedó registrado como lector de otra sede. Pide a quien lo usaba que cierre su sesión aquí, o
            avisa al supervisor.
          </p>
        </div>
      )
    case 'funciones':
      return (
        <Funciones
          dispositivo={vista.dispositivo}
          alEmpezar={() => {
            setVista({ v: 'cargando' })
            recargar()
          }}
        />
      )
    case 'lector': {
      const { Lector } = vista
      return (
        <Lector
          dispositivo={vista.dispositivo}
          guardado={vista.guardado}
          alCambiarFunciones={() => setVista({ v: 'funciones', dispositivo: vista.dispositivo })}
        />
      )
    }
  }
}
