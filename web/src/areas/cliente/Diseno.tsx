// Marco del área cliente: encabezado con la sesión y las notificaciones, aviso sin conexión y de
// versión nueva, pie con los documentos legales y el Libro de Reclamaciones (E12 §11).
import './avisos/avisos.css'

import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { useSesion } from '../../componentes/contextoSesion'
import { MENSAJE_SIN_CONEXION } from '../../componentes/errores'
import { registrarServiceWorker } from '../../sin_conexion/registro'
import { contadorVisible, nombreEnlaceAvisos, useAvisos } from './avisos/contexto'
import { ProveedorAvisos } from './avisos/Proveedor'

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
  return (
    <ProveedorAvisos>
      <Marco />
    </ProveedorAvisos>
  )
}

/** Icono de libro abierto que acompaña al enlace (E12 §11; el texto da el nombre). */
function IconoLibro() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path
        d="M3 5.5C5.5 4.5 8.5 4.5 12 6.5c3.5-2 6.5-2 9-1v13c-2.5-1-5.5-1-9 1-3.5-2-6.5-2-9-1z M12 6.5v13"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function EnlaceAvisos() {
  const { noLeidas } = useAvisos()
  const marca = contadorVisible(noLeidas)
  return (
    <Link to="/notificaciones" className="enlace-avisos" aria-label={nombreEnlaceAvisos(noLeidas)}>
      Notificaciones
      {marca && (
        <span className="contador-avisos" aria-hidden="true">
          {marca}
        </span>
      )}
    </Link>
  )
}

/**
 * Con sesión se precargan las secciones de "Mi cuenta" (cuenta/MarcoCuenta.tsx): al abrirlas, el
 * contenido aparece sin esperar la red.
 */
function usePrecargaCuenta(conCuenta: boolean) {
  useEffect(() => {
    if (!conCuenta) return
    void import('./Cuenta')
    void import('./cuenta/Privacidad')
    void import('./cuenta/Sesiones')
  }, [conCuenta])
}

function Marco() {
  const { cuenta, sinConexion, salir } = useSesion()
  usePrecargaCuenta(cuenta !== null)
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
            // En el celular esto baja a una segunda fila (base.css), así el encabezado ocupa dos
            // líneas y no cuatro sin esconder nada tras un menú (T-057).
            <div className="cuenta-sesion">
              <EnlaceAvisos />
              {/* El nombre accesible empieza con el texto visible (WCAG 2.5.3); si el nombre es
                  largo, en el celular se recorta a la vista, pero se anuncia entero. */}
              <Link to="/cuenta" aria-label={`Hola, ${cuenta.nombre.split(' ')[0]}: mi cuenta`}>
                <span className="nombre-cuenta">Hola, {cuenta.nombre.split(' ')[0]}</span>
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
            </div>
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
      <main id="principal" className="contenido" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="pie">
        <nav aria-label="Documentos legales">
          <Link to="/legal/terminos">Términos y condiciones</Link>
          <Link to="/legal/privacidad">Política de privacidad</Link>
          <Link to="/legal/politica_cancelacion">Política de cancelación</Link>
          <Link to="/libro-reclamaciones" className="enlace-libro-avisos">
            <IconoLibro />
            Libro de Reclamaciones
          </Link>
        </nav>
      </footer>
    </div>
  )
}
