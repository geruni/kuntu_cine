// Barra fija de los pasos 3 y 4 (E12 §2): contador del apartado y total. A los 60 s cambia de
// color y se anuncia; en 0 avisa a la pantalla, que muestra "Tu apartado venció".
import { useEffect, useState } from 'react'

import { contadorEnPalabras, formatoContador, nivelContador, segundosRestantes } from '../asientos/logica'

export function BarraApartado({
  venceEn,
  desfaseMs,
  total,
  alVencer,
}: {
  venceEn: string
  desfaseMs: number
  total: string
  alVencer: () => void
}) {
  const [ahora, setAhora] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setAhora(Date.now()), 1000)
    return () => clearInterval(t)
  }, [])
  const segundos = segundosRestantes(venceEn, ahora, desfaseMs)
  const nivel = nivelContador(segundos)
  useEffect(() => {
    if (nivel === 'vencido') alVencer()
  }, [nivel, alVencer])
  return (
    <div className={`barra-apartado ${nivel}`}>
      <p role="timer" aria-label={`Tiempo restante: ${contadorEnPalabras(segundos)}`}>
        Tiempo: <strong>{formatoContador(segundos)}</strong>
      </p>
      <p>
        Total: <strong className="precio">{total}</strong>
      </p>
      <p role="status" className="solo-lectores">
        {nivel === 'urgente' ? 'Queda menos de 1 minuto para que tus asientos apartados queden libres.' : ''}
      </p>
    </div>
  )
}
