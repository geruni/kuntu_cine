// Mapa de asientos accesible (E12 §4): cuadrícula ARIA con una fila por fila de la sala y un botón
// por asiento, dibujado en SVG. Una sola parada de tabulación (foco itinerante); las flechas,
// Inicio y Fin mueven el foco; Espacio o Enter eligen (el clic nativo del botón).
import { useMemo, useRef, useState, type KeyboardEvent } from 'react'

import type { AsientoMapa } from '../../../api/tipos'
import { esTecla, filasDe, moverFoco, nombreAccesible, vistaDe, type EstadoMapa, type Vista } from './logica'

/** Dibujo de un asiento: cada estado se distingue por color **y** forma (E12 §4). */
export function DibujoAsiento({ vista, tipo, numero }: { vista: Vista; tipo: string; numero?: number }) {
  const lleno = vista === 'seleccionado' || vista === 'mio'
  return (
    <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true" focusable="false" className={`dibujo ${vista}`}>
      <rect x="3" y="5" width="26" height="22" rx="5" className="cuerpo" />
      {lleno && <path d="M9.5 16.5l4.5 4.5 8.5-9.5" className="trazo-claro" />}
      {vista === 'vendido' && <path d="M10 10l12 12M22 10L10 22" className="trazo-claro" />}
      {vista === 'bloqueado' && <path d="M6 24L26 8" className="trazo" />}
      {vista === 'libre' && numero !== undefined && tipo !== 'silla_ruedas' && tipo !== 'acompanante' && (
        <text x="16" y="20.5" textAnchor="middle" className="numero">
          {numero}
        </text>
      )}
      {tipo === 'silla_ruedas' && (
        <g className="icono">
          <circle cx="26" cy="7" r="6" className="insignia" />
          <circle cx="26" cy="4.3" r="1.1" className="punto" />
          <path d="M26 5.8v3h2.4l1 2.2M24.4 7.4a2.6 2.6 0 1 0 3.4 3.4" className="linea" />
        </g>
      )}
      {tipo === 'acompanante' && (
        <g className="icono">
          <circle cx="26" cy="7" r="6" className="insignia" />
          <circle cx="26" cy="4.8" r="1.4" className="punto" />
          <path d="M23 11a3 3 0 0 1 6 0" className="linea" />
        </g>
      )}
    </svg>
  )
}

/** Patrón del rayado de "apartado"; se dibuja una vez (en la leyenda, que siempre se ve). */
function PatronesMapa() {
  return (
    <svg width="0" height="0" aria-hidden="true" focusable="false" style={{ position: 'absolute' }}>
      <defs>
        <pattern id="kc-rayado" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)">
          <rect width="2.5" height="5" fill="#5f6779" />
        </pattern>
      </defs>
    </svg>
  )
}

interface PropsMapa {
  estado: EstadoMapa
  alternar: (id: string) => void
  /** Id del mensaje que explica los asientos resaltados. */
  descripcionMarcas?: string
}

export function MapaAsientos({ estado, alternar, descripcionMarcas }: PropsMapa) {
  const filas = useMemo(() => filasDe(estado), [estado])
  const [activo, setActivo] = useState<string | null>(null)
  const botones = useRef(new Map<string, HTMLButtonElement>())

  // La parada de tabulación: el último asiento con foco, o el primero libre.
  const primero = estado.asientos.find((a) => estado.vivos.get(a.id)?.estado === 'libre') ?? estado.asientos[0]
  const parada = activo && estado.porId.has(activo) ? activo : primero?.id

  function teclas(e: KeyboardEvent<HTMLDivElement>) {
    if (!esTecla(e.key)) return
    const id = (e.target as HTMLElement).closest<HTMLButtonElement>('button[data-id]')?.dataset.id
    if (!id) return
    const destino = moverFoco(filas, id, e.key, e.ctrlKey)
    if (!destino) return
    e.preventDefault()
    setActivo(destino)
    botones.current.get(destino)?.focus()
  }

  const marcados = new Set([...estado.perdidos, ...estado.aislados])
  return (
    <div className="contenedor-mapa">
      <p className="pantalla-sala" aria-hidden="true">
        Pantalla
      </p>
      <div
        role="grid"
        aria-label="Mapa de asientos. La fila A es la más cercana a la pantalla."
        aria-describedby="leyenda-asientos"
        className="mapa"
        onKeyDown={teclas}
      >
        {filas.map((fila) => (
          <div
            role="row"
            key={fila[0]!.fila}
            className="fila-mapa"
            style={{ gridTemplateColumns: `1.5rem repeat(${estado.columnas}, 44px) 1.5rem` }}
          >
            <span className="letra-fila" aria-hidden="true">
              {fila[0]!.fila}
            </span>
            {fila.map((a) => (
              <Celda
                key={a.id}
                asiento={a}
                estado={estado}
                parada={a.id === parada}
                marcado={marcados.has(a.id) ? (estado.perdidos.includes(a.id) ? 'perdido' : 'aislado') : null}
                descripcion={marcados.has(a.id) ? descripcionMarcas : undefined}
                registrar={(el) => {
                  if (el) botones.current.set(a.id, el)
                  else botones.current.delete(a.id)
                }}
                alEnfocar={() => setActivo(a.id)}
                alternar={alternar}
              />
            ))}
            <span className="letra-fila" aria-hidden="true" style={{ gridColumn: estado.columnas + 2 }}>
              {fila[0]!.fila}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

interface PropsCelda {
  asiento: AsientoMapa
  estado: EstadoMapa
  parada: boolean
  marcado: 'perdido' | 'aislado' | null
  descripcion?: string
  registrar: (el: HTMLButtonElement | null) => void
  alEnfocar: () => void
  alternar: (id: string) => void
}

function Celda({ asiento, estado, parada, marcado, descripcion, registrar, alEnfocar, alternar }: PropsCelda) {
  const vista = vistaDe(estado, asiento.id)
  const elegible = (vista === 'libre' || vista === 'seleccionado') && !estado.miApartado
  return (
    <div role="gridcell" style={{ gridColumn: asiento.columna + 1 }}>
      <button
        ref={registrar}
        type="button"
        data-id={asiento.id}
        className={`asiento${marcado ? ` marca-${marcado}` : ''}`}
        tabIndex={parada ? 0 : -1}
        aria-label={nombreAccesible(estado, asiento)}
        aria-pressed={vista === 'seleccionado' || vista === 'mio'}
        aria-disabled={elegible ? undefined : true}
        aria-describedby={descripcion}
        onFocus={alEnfocar}
        onClick={() => {
          if (elegible) alternar(asiento.id)
        }}
      >
        <DibujoAsiento vista={vista} tipo={asiento.tipo} numero={asiento.numero} />
      </button>
    </div>
  )
}

/** Leyenda de los estados (E12 §2, paso 2) con el mismo dibujo que el mapa. */
export function Leyenda() {
  const elementos: { vista: Vista; tipo: string; texto: string }[] = [
    { vista: 'libre', tipo: 'regular', texto: 'Libre' },
    { vista: 'seleccionado', tipo: 'regular', texto: 'Tu selección' },
    { vista: 'apartado', tipo: 'regular', texto: 'Apartado por otra persona' },
    { vista: 'vendido', tipo: 'regular', texto: 'Vendido' },
    { vista: 'bloqueado', tipo: 'regular', texto: 'No disponible' },
    { vista: 'libre', tipo: 'silla_ruedas', texto: 'Espacio para silla de ruedas' },
    { vista: 'libre', tipo: 'acompanante', texto: 'Asiento para acompañante' },
  ]
  return (
    <>
      <PatronesMapa />
      <ul className="leyenda" id="leyenda-asientos" aria-label="Leyenda">
        {elementos.map((e) => (
          <li key={e.texto}>
            <DibujoAsiento vista={e.vista} tipo={e.tipo} />
            {e.texto}
          </li>
        ))}
      </ul>
    </>
  )
}
