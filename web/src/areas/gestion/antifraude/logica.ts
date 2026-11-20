// Lógica de las alertas antifraude (E09 §13), sin React.
import type { AlertaAntifraude } from '../../../api/tipos'

export const NOMBRE_REGLA: Record<string, string> = {
  tarjetas_distintas: 'Muchas tarjetas rechazadas',
  velocidad_compras: 'Compras muy seguidas',
  acaparamiento: 'Acaparamiento de entradas',
  reventa_intensiva: 'Reventa intensiva',
}

const numero = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/** El `detalle` de cada regla en una frase. Lo que no se reconoce se lista tal cual. */
export function detalleEnPalabras(a: Pick<AlertaAntifraude, 'regla' | 'detalle'>): string {
  const d = a.detalle ?? {}
  switch (a.regla) {
    case 'tarjetas_distintas':
      if (numero(d.medios_rechazados) !== null) {
        return `${String(d.medios_rechazados)} medios de pago distintos rechazados en ${String(numero(d.ventana_min) ?? 60)} minutos.`
      }
      break
    case 'velocidad_compras':
      if (numero(d.compras_completadas) !== null) {
        return `${String(d.compras_completadas)} compras completadas en ${String(numero(d.ventana_min) ?? 60)} minutos${
          numero(d.maximo) !== null ? ` (el máximo es ${String(d.maximo)})` : ''
        }.`
      }
      break
    case 'acaparamiento':
      if (numero(d.entradas_vivas) !== null) return `${String(d.entradas_vivas)} entradas vigentes para una misma función.`
      break
    case 'reventa_intensiva':
      if (numero(d.ofertas_publicadas) !== null) {
        return `${String(d.ofertas_publicadas)} ofertas de reventa en ${String(numero(d.ventana_dias) ?? 7)} días.`
      }
      break
  }
  const partes = Object.entries(d).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
  return partes.length ? partes.join(' · ') : 'Sin detalle.'
}
