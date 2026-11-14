// Mapa de asientos accesible (E12 §4): cuadrícula ARIA con una fila por fila de la sala y un botón
// por asiento, dibujado en SVG. Una sola parada de tabulación (foco itinerante); las flechas,
// Inicio y Fin mueven el foco; Espacio o Enter eligen (el clic nativo del botón).
import { useMemo, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'

import type { AsientoMapa } from '../../../api/tipos'
import { soles } from '../../../componentes/formatos'
import { esTecla, filasDe, moverFoco, nombreAccesible, precioDe, vistaDe, type EstadoMapa, type Vista } from './logica'

/**
 * Dibujo de un asiento como butaca: respaldo, dos apoyabrazos y cojín. Cada estado se distingue por
 * color **y** forma (E12 §4): libre (contorno), seleccionado (relleno dorado + ✓), apartado (rayado),
 * vendido (relleno oscuro + ✕), bloqueado (diagonal). El asiento prime lleva el cojín largo; silla de
 * ruedas y acompañante, su icono en el respaldo.
 */
export function DibujoAsiento({ vista, tipo, numero }: { vista: Vista; tipo: string; numero?: number }) {
  const lleno = vista === 'seleccionado' || vista === 'mio'
  const silla = tipo === 'silla_ruedas'
  const especial = silla || tipo === 'acompanante'
  return (
    <svg
      viewBox="0 0 36 34"
      width="34"
      height="33"
      aria-hidden="true"
      focusable="false"
      className={`dibujo ${vista} tipo-${tipo}`}
    >
      {!silla && (
        <>
          <rect x="0.75" y="11" width="6" height="19" rx="3" className="brazo" />
          <rect x="29.25" y="11" width="6" height="19" rx="3" className="brazo" />
          {tipo === 'prime' ? (
            <rect x="7" y="21.5" width="22" height="10" rx="3.5" className="cojin" />
          ) : (
            <rect x="7" y="24" width="22" height="7" rx="3" className="cojin" />
          )}
        </>
      )}
      {/* Respaldo 26 × 21 con radio 9 9 4 4. */}
      <path d="M14 1.5h8a9 9 0 0 1 9 9v8a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4v-8a9 9 0 0 1 9-9z" className="cuerpo" />
      {lleno && <path d="M12.5 12l4 4 7-7.5" className="trazo-oscuro" />}
      {vista === 'vendido' && <path d="M13.5 7.5l9 9M22.5 7.5l-9 9" className="trazo-marca" />}
      {vista === 'bloqueado' && <path d="M7.5 19.5L28.5 4" className="trazo-marca" />}
      {vista === 'libre' && numero !== undefined && !especial && (
        <text x="18" y="16" textAnchor="middle" className="numero">
          {numero}
        </text>
      )}
      {silla && vista !== 'vendido' && vista !== 'bloqueado' && (
        <g className="icono">
          <circle cx="18.6" cy="5.6" r="1.6" className="punto" />
          <path d="M18.6 8.3v4.6h4l1.6 3.6M16.2 10.6a4 4 0 1 0 5.4 5.2" className="linea" />
        </g>
      )}
      {tipo === 'acompanante' && vista !== 'vendido' && vista !== 'bloqueado' && (
        <g className="icono">
          <circle cx="18" cy="7.4" r="2.4" className="punto" />
          <path d="M13.2 16.5a4.8 4.8 0 0 1 9.6 0" className="linea" />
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
          <rect width="2.5" height="5" fill="#8c8579" />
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
        {filas.map((fila, i) => (
          <div
            role="row"
            key={fila[0]!.fila}
            className="fila-mapa"
            // `--fila`: orden de la cascada de entrada (desde la pantalla hacia atrás).
            style={{ gridTemplateColumns: `1.5rem repeat(${estado.columnas}, 44px) 1.5rem`, '--fila': i } as CSSProperties}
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
    <div
      role="gridcell"
      // `--dist`: distancia al centro de la fila, para que la cascada vaya del centro a los lados.
      style={{ gridColumn: asiento.columna + 1, '--dist': Math.abs(asiento.columna - (estado.columnas + 1) / 2) } as CSSProperties}
    >
      <button
        ref={registrar}
        type="button"
        data-id={asiento.id}
        // Etiqueta que aparece un momento al elegir el asiento (solo visual: el nombre accesible es
        // el `aria-label`).
        data-etiqueta={etiquetaVisual(asiento, estado)}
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

function etiquetaVisual(asiento: AsientoMapa, estado: EstadoMapa): string {
  const precio = precioDe(asiento, estado.precios)
  return `${asiento.fila}${asiento.numero}${precio ? ` · ${soles(precio)}` : ''}`
}

/** Leyenda de los estados (E12 §2, paso 2) con el mismo dibujo que el mapa. */
export function Leyenda() {
  const elementos: { vista: Vista; tipo: string; texto: string }[] = [
    { vista: 'libre', tipo: 'regular', texto: 'Libre' },
    { vista: 'libre', tipo: 'prime', texto: 'Prime' },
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
