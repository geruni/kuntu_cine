// Estado del mapa de gestión (bloqueos y cortesías; duda 299): la instantánea de `GET …/mapa`
// con la selección propia de esta área (solo asientos libres, sin el tope de 10 del cliente).
import { useMemo, useState } from 'react'

import { api } from '../../../api/cliente'
import type { MapaFuncion } from '../../../api/tipos'
import { useDatos } from '../../../componentes/datos'
import { aplicarInstantanea, type EstadoMapa } from '../../cliente/asientos/logica'

/** Alterna un asiento en la selección si está libre (sin tope: lo pone el servidor). */
export function alternarLibre(estado: EstadoMapa, id: string): EstadoMapa {
  if (estado.vivos.get(id)?.estado !== 'libre') return estado
  const ya = estado.seleccion.includes(id)
  return { ...estado, seleccion: ya ? estado.seleccion.filter((x) => x !== id) : [...estado.seleccion, id], anuncio: '' }
}

export function useMapaGestion(funcionId: string, vuelta: number) {
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/funciones/{funcion_id}/mapa', { ruta: { funcion_id: funcionId }, senal }),
    [funcionId, vuelta],
  )
  const mapa: MapaFuncion | null = carga.estado === 'listo' ? carga.datos : null
  const base = useMemo(() => (mapa ? aplicarInstantanea(null, mapa, Date.parse(mapa.generado_en)) : null), [mapa])
  // La selección va con su instantánea: con un mapa nuevo empieza vacía (lo elegido pudo dejar de
  // estar libre).
  const [sel, setSel] = useState<{ de: MapaFuncion | null; ids: string[] }>({ de: null, ids: [] })
  const estado: EstadoMapa | null = base ? { ...base, seleccion: sel.de === mapa ? sel.ids : [] } : null
  const alternar = (id: string) => {
    if (estado) setSel({ de: mapa, ids: alternarLibre(estado, id).seleccion })
  }
  const limpiar = () => setSel({ de: null, ids: [] })
  return { carga, reintentar, mapa, estado, alternar, limpiar }
}
