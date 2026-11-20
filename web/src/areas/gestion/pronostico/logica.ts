// Lógica de la pantalla de pronóstico (RF-OPE-04; E07 §14; dudas 337, 340 y 342), sin React.
import type { CorridaPronostico } from '../../../api/tipos'

export const ESTADO_CORRIDA: Record<string, string> = {
  pendiente: 'En cálculo',
  completada: 'Completada',
  fallida: 'Fallida',
}

export const esFinal = (estado: string) => estado === 'completada' || estado === 'fallida'

/** Una métrica de `metricas` (fracción, número JSON de 4 decimales) como "21.2 %". Sin float: se
 * opera sobre el texto del número, en enteros. */
export function porcentajeMetrica(valor: number | null | undefined): string {
  if (valor === null || valor === undefined || !Number.isFinite(valor) || valor < 0) return '—'
  const m = /^(\d+)(?:\.(\d+))?$/.exec(String(valor))
  if (!m) return '—'
  // Cienmilésimas (las métricas traen 4 decimales; si trajeran más, se truncan) y un solo redondeo
  // a décimas de punto porcentual, con empate hacia arriba: 1 décima de % = 100 cienmilésimas.
  const cienmil = Number(m[1]) * 100_000 + Number((m[2] ?? '').padEnd(5, '0').slice(0, 5))
  const decimasPct = Math.floor((cienmil + 50) / 100)
  return `${Math.trunc(decimasPct / 10)}.${decimasPct % 10} %`
}

/** "0.235" → "23.5 %" (ocupación esperada, texto de 3 decimales). */
export function porcentajeOcupacion(fraccion: string): string {
  const m = /^(\d+)(?:\.(\d{1,3}))?$/.exec(fraccion.trim())
  if (!m) return '—'
  const mil = Number(m[1]) * 1000 + Number((m[2] ?? '').padEnd(3, '0'))
  return `${Math.trunc(mil / 10)}.${mil % 10} %`
}

/** Si el modelo le gana a la línea base, en palabras (E09 §15.3 paso 4). */
export function veredicto(c: Pick<CorridaPronostico, 'estado' | 'supera_linea_base'>): string {
  if (c.estado === 'pendiente') return 'Todavía se está calculando.'
  if (c.estado === 'fallida') return 'No se pudo calcular. Pide otra corrida.'
  if (c.supera_linea_base === false) {
    return 'No supera a la línea base (el promedio de las 4 semanas anteriores): los precios no usan este pronóstico.'
  }
  return 'Supera a la línea base: los precios usan este pronóstico.'
}

export interface Sondeo {
  cancelar: () => void
}

/**
 * Vuelve a pedir las corridas cada `intervaloMs` hasta que la pedida pase a `completada` o
 * `fallida` (≈ 2 s con el modelo en memoria, ≈ 17 s si el worker acaba de arrancar), o hasta
 * `maxIntentos`. Un error de red no corta el sondeo: se reintenta en la siguiente vuelta.
 */
export function sondearCorrida({
  id,
  pedir,
  alCambiar,
  alTerminar,
  intervaloMs = 2_000,
  maxIntentos = 90,
}: {
  id: string
  pedir: () => Promise<CorridaPronostico[]>
  alCambiar: (corrida: CorridaPronostico | null) => void
  alTerminar: (motivo: 'final' | 'agotado') => void
  intervaloMs?: number
  maxIntentos?: number
}): Sondeo {
  let activo = true
  let intentos = 0
  let reloj: ReturnType<typeof setTimeout> | null = null

  const vuelta = async () => {
    if (!activo) return
    intentos += 1
    try {
      const corridas = await pedir()
      if (!activo) return
      const corrida = corridas.find((c) => c.id === id) ?? null
      alCambiar(corrida)
      if (corrida && esFinal(corrida.estado)) {
        activo = false
        alTerminar('final')
        return
      }
    } catch {
      // Se reintenta en la siguiente vuelta.
    }
    if (!activo) return
    if (intentos >= maxIntentos) {
      activo = false
      alTerminar('agotado')
      return
    }
    reloj = setTimeout(() => void vuelta(), intervaloMs)
  }

  reloj = setTimeout(() => void vuelta(), intervaloMs)
  return {
    cancelar: () => {
      activo = false
      if (reloj) clearTimeout(reloj)
    },
  }
}
