// Resultado a pantalla completa (E12 §8): verde o rojo, con el motivo en palabras. Si la entrada
// exige verificación (RF-ING-05), una franja ámbar por cada cosa que hay que tocar para seguir.
// Mientras se ve, el lector no lee otro QR.
import { useEffect, useRef, useState } from 'react'

import { franjas as franjasDe, textoResultado, type DatosResultado } from './textos'

/** Cuánto se ve el resultado si nadie lo toca (sin franjas pendientes). */
const DURA_ACEPTADA_MS = 2500
const DURA_RECHAZADA_MS = 5000

export function Resultado({ datos, alCerrar }: { datos: DatosResultado; alCerrar: () => void }) {
  const aceptada = datos.resultado === 'aceptada'
  const { titulo, detalle } = textoResultado(datos)
  const [pendientes, setPendientes] = useState(() => franjasDe(datos.verificar))
  const primero = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    primero.current?.focus()
  }, [pendientes.length])

  useEffect(() => {
    if (pendientes.length > 0) return
    const t = setTimeout(alCerrar, aceptada ? DURA_ACEPTADA_MS : DURA_RECHAZADA_MS)
    return () => clearTimeout(t)
  }, [pendientes.length, aceptada, alCerrar])

  return (
    <div
      className={`resultado ${aceptada ? 'resultado-ok' : 'resultado-mal'}`}
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="resultado-titulo"
      aria-describedby={detalle ? 'resultado-detalle' : undefined}
      // Tocar cualquier parte sigue, salvo que falte verificar algo.
      onClick={() => {
        if (pendientes.length === 0) alCerrar()
      }}
    >
      <p className="resultado-icono" aria-hidden="true">
        {aceptada ? '✓' : '✕'}
      </p>
      <h2 id="resultado-titulo" className="resultado-titulo">
        {titulo}
      </h2>
      {detalle && (
        <p id="resultado-detalle" className="resultado-detalle">
          {detalle}
        </p>
      )}
      {pendientes.map((f, i) => (
        <button
          key={f.clave}
          ref={i === 0 ? primero : undefined}
          type="button"
          className="franja-verificar"
          onClick={(e) => {
            e.stopPropagation()
            setPendientes((antes) => antes.filter((x) => x.clave !== f.clave))
          }}
        >
          <span className="franja-texto">{f.texto}</span>
          <span className="franja-accion">Toca cuando lo hayas comprobado</span>
        </button>
      ))}
      {pendientes.length === 0 && (
        <button ref={primero} type="button" className="boton resultado-seguir"
          onClick={(e) => {
            e.stopPropagation()
            alCerrar()
          }}
        >
          Siguiente
        </button>
      )}
    </div>
  )
}
