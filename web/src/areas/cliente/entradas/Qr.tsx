// QR de una entrada como SVG en la página (img-src no hace falta: no hay imagen externa).
import { useMemo } from 'react'

import { matrizQr, pixelesPorModulo } from './qr'

export function Qr({ texto, etiqueta }: { texto: string; etiqueta: string }) {
  const { lado, camino } = useMemo(() => matrizQr(texto), [texto])
  return (
    <svg
      className="qr"
      role="img"
      aria-label={etiqueta}
      viewBox={`0 0 ${lado} ${lado}`}
      width={lado * pixelesPorModulo(lado)}
      height={lado * pixelesPorModulo(lado)}
      shapeRendering="crispEdges"
      xmlns="http://www.w3.org/2000/svg"
    >
      <rect width={lado} height={lado} fill="#fff" />
      <path d={camino} fill="#000" />
    </svg>
  )
}
