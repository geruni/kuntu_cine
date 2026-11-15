// Orden de Mis entradas: las de funciones por venir primero (E07 §7), de la más cercana a la
// más lejana; luego las demás, de la más reciente a la más antigua.
import type { Entrada } from '../../../api/tipos'

const inicio = (e: Entrada) => ('inicia_en' in e.funcion ? Date.parse(e.funcion.inicia_en) : 0)
const fin = (e: Entrada) => ('termina_en' in e.funcion ? Date.parse(e.funcion.termina_en) : 0)

/** Una entrada sigue "próxima" mientras se pueda usar: vigente o en reventa y la función no terminó. */
export function esProxima(e: Entrada, ahoraMs: number): boolean {
  return (e.estado === 'vigente' || e.estado === 'en_reventa') && fin(e) > ahoraMs
}

export function ordenarEntradas(entradas: readonly Entrada[], ahoraMs: number) {
  const proximas = entradas.filter((e) => esProxima(e, ahoraMs))
  const anteriores = entradas.filter((e) => !esProxima(e, ahoraMs))
  const porAsiento = (a: Entrada, b: Entrada) => a.asiento_etiqueta.localeCompare(b.asiento_etiqueta, 'es', { numeric: true })
  proximas.sort((a, b) => inicio(a) - inicio(b) || porAsiento(a, b))
  anteriores.sort((a, b) => inicio(b) - inicio(a) || porAsiento(a, b))
  return { proximas, anteriores }
}
