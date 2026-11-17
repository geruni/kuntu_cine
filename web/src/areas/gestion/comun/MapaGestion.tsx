// Mapa de una función para el personal de gestión (bloqueos y cortesías; duda 299). Reusa el dibujo
// accesible de T-020 (`MapaAsientos`, cuadrícula ARIA, teclado, leyenda) pero no el reductor del
// cliente: aquí no hay apartado ni tope de 10 asientos (una cortesía masiva pasa de 20). Se elige
// solo lo `libre`; el mapa se vuelve a pedir tras cada acción (no escucha el canal en vivo: el
// servidor responde `ASIENTO_NO_DISPONIBLE` si algo cambió).
import '../../cliente/asientos/asientos.css'

import { ErrorConReintento, Esqueleto } from '../../../componentes/Estados'
import { etiquetasDe, type EstadoMapa } from '../../cliente/asientos/logica'
import { Leyenda, MapaAsientos } from '../../cliente/asientos/Mapa'
import type { useMapaGestion } from './mapa'

export function MapaGestion({
  carga,
  reintentar,
  estado,
  alAlternar,
}: {
  carga: ReturnType<typeof useMapaGestion>['carga']
  reintentar: () => void
  estado: EstadoMapa | null
  alAlternar: (id: string) => void
}) {
  if (carga.estado === 'cargando') return <Esqueleto filas={2} etiqueta="Cargando el mapa" />
  if (carga.estado === 'error') return <ErrorConReintento error={carga.error} reintentar={reintentar} />
  if (!estado) return null
  const elegidos = etiquetasDe(estado, estado.seleccion)
  return (
    <div className="seccion">
      <Leyenda />
      <MapaAsientos estado={estado} alternar={alAlternar} />
      <p className="meta" aria-live="polite">
        {elegidos.length === 0
          ? 'Elige asientos libres en el mapa.'
          : `${elegidos.length} ${elegidos.length === 1 ? 'asiento elegido' : 'asientos elegidos'}: ${elegidos.join(', ')}.`}
      </p>
    </div>
  )
}
