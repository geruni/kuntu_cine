// Marco del área cliente: encabezado con la sesión, aviso sin conexión y de versión nueva, pie
// con los documentos legales.
import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { useSesion } from '../../componentes/contextoSesion'
import { MENSAJE_SIN_CONEXION } from '../../componentes/errores'
import { registrarServiceWorker } from '../../sin_conexion/registro'

function useEnLinea(): boolean {
  const [enLinea, setEnLinea] = useState(() => navigator.onLine)
  useEffect(() => {
    const si = () => setEnLinea(true)
    const no = () => setEnLinea(false)
    window.addEventListener('online', si)
    window.addEventListener('offline', no)
    return () => {
      window.removeEventListener('online', si)
      window.removeEventListener('offline', no)
    }
  }, [])
  return enLinea
}

function useVersionNueva(): (() => void) | null {
  const [actualizar, setActualizar] = useState<(() => void) | null>(null)
  useEffect(() => registrarServiceWorker((fn) => setActualizar(() => fn)), [])
  return actualizar
}

export function Diseno() {
  const { cuenta, sinConexion, salir } = useSesion()
  const enLinea = useEnLinea()
  const actualizar = useVersionNueva()
  const ubicacion = useLocation()
  const navegar = useNavigate()
  const volver = encodeURIComponent(ubicacion.pathname + ubicacion.search)
  const enIngreso = ubicacion.pathname === '/ingresar'

  return (
    <div className="app">
      <a className="saltar" href="#principal">
        Saltar al contenido
      </a>
      <header className="encabezado">
        <Link to="/" className="marca" aria-label="Kuntur Cines, ir a la cartelera">
          <span className="marca-pastilla" aria-hidden="true">
            <img src="/marca/kuntur-simbolo.svg" alt="" width={36} height={12} />
          </span>
          <span className="marca-texto">
            Kuntur <span>Cines</span>
          </span>
        </Link>
        <div className="cuenta">
          {/* Sin conexión la sesión no se confirma, pero las entradas guardadas sí se ven (E12 §7). */}
          {(cuenta || sinConexion) && <Link to="/entradas">Mis entradas</Link>}
          {cuenta ? (
            <>
              {/* El nombre accesible empieza con el texto visible (WCAG 2.5.3). */}
              <Link to="/cuenta" aria-label={`Hola, ${cuenta.nombre.split(' ')[0]}: mi cuenta`}>
                Hola, {cuenta.nombre.split(' ')[0]}
              </Link>
              <button
                type="button"
                className="boton-enlace"
                // Primero se sale de la pantalla actual: si esta exige sesión, al quedar sin
                // cuenta mandaría a "ingresar" en lugar de a la cartelera.
                onClick={() => void Promise.resolve(navegar('/')).then(salir)}
              >
                Salir
              </button>
            </>
          ) : (
            !enIngreso && <Link to={`/ingresar?volver=${volver}`}>Ingresar</Link>
          )}
        </div>
      </header>
      {/* Mis entradas muestra su propia franja, con la hora de la última actualización. */}
      {!enLinea && ubicacion.pathname !== '/entradas' && (
        <div className="franja sin-red" role="status">
          {MENSAJE_SIN_CONEXION}
        </div>
      )}
      {actualizar && (
        <div className="franja version" role="status">
          <span>Hay una versión nueva de la aplicación.</span>
          <button type="button" className="boton secundario" onClick={actualizar}>
            Actualizar
          </button>
        </div>
      )}
      <main id="principal" className="contenido">
        <Outlet />
      </main>
      <footer className="pie">
        <nav aria-label="Documentos legales">
          <Link to="/legal/terminos">Términos y condiciones</Link>
          <Link to="/legal/privacidad">Política de privacidad</Link>
          <Link to="/legal/politica_cancelacion">Política de cancelación</Link>
        </nav>
      </footer>
    </div>
  )
}
