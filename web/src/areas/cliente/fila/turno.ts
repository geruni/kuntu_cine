// Pedir turno para una función (E07 §5): lo usa el mapa cuando le falta el pase. La fila es una
// condición previa que, en el caso normal, no se ve (E12 §2): en `general` sin congestión la
// respuesta es `admitido` y se sigue al mapa sin pasar por la sala de espera.
import { api, ErrorApi } from '../../../api/cliente'

export type ResultadoTurno =
  | { tipo: 'admitido' }
  | { tipo: 'esperar'; ambito: string }
  | { tipo: 'agotada' }
  /** El ámbito no existe (p. ej. preventa recién cerrada y aún sin `general`). */
  | { tipo: 'sin_fila' }

export async function pedirTurnoDeFuncion(funcionId: string, senal?: AbortSignal): Promise<ResultadoTurno> {
  const detalle = await api.get('/api/v1/funciones/{funcion_id}', { ruta: { funcion_id: funcionId }, senal })
  const ambito = detalle.ambito_fila
  try {
    const turno = await api.post('/api/v1/filas/{ambito}/turnos', { ruta: { ambito }, senal })
    return turno.estado_turno === 'admitido' ? { tipo: 'admitido' } : { tipo: 'esperar', ambito }
  } catch (e) {
    if (e instanceof ErrorApi && e.codigo === 'FILA_AGOTADA') return { tipo: 'agotada' }
    if (e instanceof ErrorApi && e.codigo === 'NO_ENCONTRADO') return { tipo: 'sin_fila' }
    // Sin Redis (503) o sin red: la sala de espera sabe reintentar en silencio.
    if (e instanceof ErrorApi && e.estado >= 500) return { tipo: 'esperar', ambito }
    throw e
  }
}

/** Ruta de la sala de espera. La función viaja en la consulta para sobrevivir a una recarga. */
export function rutaFila(ambito: string, funcionId: string): string {
  return `/fila/${encodeURIComponent(ambito)}?funcion=${encodeURIComponent(funcionId)}`
}
