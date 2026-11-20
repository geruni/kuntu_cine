// Lecturas de una función que comparten la cartelera y la ficha. Solo presentan lo que manda el
// servidor (disponibilidad, hora de inicio): no deciden nada de la venta.
import type { FuncionResumen } from '../../api/tipos'
import { duracion } from '../../componentes/formatos'

export type NivelButacas = 'agotada' | 'pocas' | 'hay'

/** Bajo este porcentaje de butacas libres se avisa "pocas". */
const UMBRAL_POCAS = 0.2

export function nivelDeButacas({ libres, capacidad }: FuncionResumen['disponibilidad']): NivelButacas {
  if (libres <= 0) return 'agotada'
  if (capacidad > 0 && libres / capacidad <= UMBRAL_POCAS) return 'pocas'
  return 'hay'
}

/** Texto corto para acompañar el horario; null cuando no hay nada que advertir. */
export function avisoDeButacas(d: FuncionResumen['disponibilidad']): string | null {
  const nivel = nivelDeButacas(d)
  if (nivel === 'agotada') return 'Sin butacas libres'
  if (nivel === 'pocas') return d.libres === 1 ? 'Queda 1 butaca' : `Quedan ${d.libres} butacas`
  return null
}

/** Fracción ocupada (0 a 1), para la barrita de la sala. */
export function ocupacion({ libres, capacidad }: FuncionResumen['disponibilidad']): number {
  if (capacidad <= 0) return 0
  return Math.min(1, Math.max(0, (capacidad - libres) / capacidad))
}

/**
 * "Empieza en 25 min" si falta poco (menos de 3 h); null si ya empezó o falta mucho. Es solo un
 * aviso de pantalla con el reloj del navegador: la venta la cierra el servidor.
 */
export function faltaPara(iniciaEn: string, ahora: Date): string | null {
  const minutos = Math.round((new Date(iniciaEn).getTime() - ahora.getTime()) / 60_000)
  if (minutos < 1 || minutos >= 180) return null
  return `Empieza en ${duracion(minutos)}`
}

/** Funciones que aún no empiezan, de la más próxima a la más lejana. */
export function proximas(funciones: FuncionResumen[], ahora: Date): FuncionResumen[] {
  const t = ahora.getTime()
  return funciones
    .filter((f) => new Date(f.inicia_en).getTime() > t)
    .sort((a, b) => a.inicia_en.localeCompare(b.inicia_en))
}
