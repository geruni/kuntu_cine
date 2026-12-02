// Marco de las áreas del personal (taquilla, puerta, gestión). Está aparte del ingreso porque la
// portada de gestión lo usa sin cargarse bajo demanda: aquí no se importa nada pesado.
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useSesion } from '../contextoSesion'

/**
 * Marco de un área del personal: encabezado con el área y la sesión, y el contenido. `alSalir`
 * reemplaza al cierre directo de la sesión: la puerta lo usa para avisar si quedan validaciones sin
 * enviar antes de borrar los datos del dispositivo.
 */
export function MarcoPersonal({
  area,
  ancho = false,
  alSalir,
  children,
}: {
  area: string
  ancho?: boolean
  alSalir?: () => void
  children: ReactNode
}) {
  const { cuenta, salir } = useSesion()
  return (
    <div className="app">
      <a className="saltar no-imprimir" href="#principal">
        Saltar al contenido
      </a>
      <header className={`encabezado no-imprimir${ancho ? ' encabezado-ancho' : ''}`}>
        <Link to="/" className="marca" aria-label={`Kuntur ${area}, ir a la cartelera de Kuntur Cines`}>
          <span className="marca-pastilla" aria-hidden="true">
            <img src="/marca/kuntur-simbolo.svg" alt="" width={36} height={12} />
          </span>
          <span className="marca-texto">
            Kuntur <span>{area}</span>
          </span>
        </Link>
        {cuenta?.tipo === 'personal' && (
          <div className="cuenta">
            <span>{cuenta.nombre}</span>
            <button type="button" className="boton-enlace" onClick={() => (alSalir ? alSalir() : void salir())}>
              Salir
            </button>
          </div>
        )}
      </header>
      <main id="principal" className={`contenido${ancho ? ' contenido-ancho' : ''}`} tabIndex={-1}>
        {children}
      </main>
    </div>
  )
}
