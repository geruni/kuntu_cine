// Lógica de reventa y cancelaciones (E12 §3; E07 §6 y §9), sin React ni red: así se prueba con
// Vitest. El servidor manda (E12 §1.5): aquí solo se valida lo que la persona escribe, se estima la
// comisión antes de publicar y se pasan a palabras los estados que responde la API. Ningún monto
// calculado aquí viaja al servidor.
import type { Compra, Entrada, FuncionResumen, OfertaReventa, OpcionCancelacion } from '../../../api/tipos'
import { aCentimos, fechaLima, solesDeCentimos } from '../../../componentes/formatos'

/**
 * `reventa_comision_pct` por omisión (E02 §10). Ninguna ruta del cliente lo expone (duda 290): la
 * web lo usa solo para el estimado que se ve antes de publicar; lo que vale es lo que devuelve
 * `POST /reventas` (`comision`, `neto`).
 */
export const COMISION_ESTIMADA_PCT = 10

/** Múltiplo de 0,50 (E09 §11.1, RN-14). */
const PASO_CENTIMOS = 50

/** Lo que la persona escribe ("18", "18.5", "18,50") → texto de la API ("18.50"), o null si no es un monto. */
export function normalizarPrecio(texto: string): string | null {
  const m = /^(\d{1,5})(?:[.,](\d{1,2}))?$/.exec(texto.trim())
  if (!m) return null
  return `${Number(m[1])}.${(m[2] ?? '').padEnd(2, '0')}`
}

/** Error del campo precio (o null si está bien). El tope es lo que se pagó por la entrada (RN-31). */
export function errorDePrecio(texto: string, pagado: string): string | null {
  if (texto.trim() === '') return 'Escribe el precio de reventa.'
  const precio = normalizarPrecio(texto)
  if (precio === null) return 'Escribe un monto como 18.00.'
  const c = aCentimos(precio)
  if (c <= 0) return 'El precio debe ser mayor a S/ 0.00.'
  if (c % PASO_CENTIMOS !== 0) return 'El precio debe terminar en .00 o .50.'
  if (c > aCentimos(pagado)) return `No puede ser mayor a lo que pagaste (${solesDeCentimos(aCentimos(pagado))}).`
  return null
}

/**
 * Comisión y neto estimados, en céntimos enteros (nunca float). Redondea al céntimo, mitad hacia
 * arriba, como `redondear_centimo` del servidor (E09 §1).
 */
export function estimarMontos(precio: string, pct = COMISION_ESTIMADA_PCT): { comision: string; neto: string } {
  const c = aCentimos(precio)
  const comision = Math.floor((c * pct + 50) / 100)
  return { comision: aTexto(comision), neto: aTexto(c - comision) }
}

const aTexto = (centimos: number) => `${Math.trunc(centimos / 100)}.${String(centimos % 100).padStart(2, '0')}`

/** La tarjeta ofrece revender solo lo que el servidor marcó revendible y sigue vigente (RN-31). */
export const puedeRevender = (e: Pick<Entrada, 'estado' | 'revendible'>) => e.estado === 'vigente' && e.revendible

export const ESTADO_OFERTA: Record<OfertaReventa['estado'], string> = {
  publicada: 'Publicada',
  vendida: 'Vendida',
  retirada: 'Retirada',
  expirada: 'Venció sin venderse',
}

/** Qué le pasa a la persona con cada estado de su oferta (E05 §2.5). */
export function detalleOferta(o: Pick<OfertaReventa, 'estado' | 'neto'>): string {
  switch (o.estado) {
    case 'publicada':
      return 'Mientras esté publicada, tu entrada no muestra su QR. Puedes retirarla cuando quieras, salvo si alguien la está pagando.'
    case 'vendida':
      return `Se vendió. Te devolveremos ${solesDeCentimos(aCentimos(o.neto))} al medio con el que pagaste la entrada.`
    case 'retirada':
      return 'La retiraste (o se canceló la función). Tu entrada volvió a mostrar su QR.'
    case 'expirada':
      return 'La función empezó sin que se vendiera. Tu entrada volvió a mostrar su QR.'
  }
}

export const ESTADO_OPCION: Record<OpcionCancelacion['estado'], string> = {
  pendiente: 'Por elegir',
  reembolso_elegido: 'Elegiste el reembolso',
  cambio_elegido: 'Elegiste el cambio de función',
  reembolso_automatico: 'Reembolso automático',
}

/** La opción de una compra: la pendiente primero; si no hay, la más reciente. */
export function opcionDe(opciones: readonly OpcionCancelacion[], compraId: string): OpcionCancelacion | null {
  const deCompra = opciones.filter((o) => o.compra_id === compraId)
  return deCompra.find((o) => o.estado === 'pendiente') ?? deCompra.at(-1) ?? null
}

export const pendientes = (opciones: readonly OpcionCancelacion[]) => opciones.filter((o) => o.estado === 'pendiente')

/** Qué puede hacer la persona con una compra completada del historial (E09 §7). */
export type Cancelable =
  | { tipo: 'si'; monto: string | null }
  | { tipo: 'en_reventa' }
  | { tipo: 'no' }

/**
 * Si se ofrece "Cancelar compra". El plazo de 2 h lo decide el servidor (`FUERA_DE_PLAZO`): la web
 * no conoce `reembolso_plazo_min`. El monto que se muestra es el `total` de la compra solo cuando
 * todas sus entradas siguen vigentes (entonces el reembolso es ese total, E09 §7); si no, null y la
 * pantalla lista el precio de cada entrada vigente, tal como lo mandó la API.
 */
export function cancelable(
  c: Pick<Compra, 'estado' | 'origen' | 'items' | 'entradas' | 'reembolsos' | 'total'>,
): Cancelable {
  if (c.estado !== 'completada' || c.origen === 'regularizacion') return { tipo: 'no' }
  if (c.reembolsos.some((r) => r.motivo === 'cancelacion_cliente')) return { tipo: 'no' }
  if (c.entradas.some((e) => e.estado === 'en_reventa')) return { tipo: 'en_reventa' }
  const vigentes = c.entradas.filter((e) => e.estado === 'vigente')
  if (vigentes.length === 0) return { tipo: 'no' }
  const todas = vigentes.length === c.items.length && c.entradas.length === c.items.length
  return { tipo: 'si', monto: todas ? c.total : null }
}

/** Reembolso que el servidor creó al cancelar la compra (o null si aún no hay). */
export const reembolsoDeCancelacion = (c: Pick<Compra, 'reembolsos'>) =>
  c.reembolsos.find((r) => r.motivo === 'cancelacion_cliente') ?? null

/** Asientos elegidos para el cambio: exactamente tantos como entradas anuladas (E09 §8). */
export function errorDeCambio(elegidos: number, necesarios: number): string | null {
  if (elegidos === necesarios) return null
  const faltan = necesarios - elegidos
  if (faltan > 0) return faltan === 1 ? 'Elige 1 asiento más.' : `Elige ${faltan} asientos más.`
  return necesarios === 1 ? 'Elige solo 1 asiento.' : `Elige solo ${necesarios} asientos.`
}

/** Funciones a las que se puede cambiar: la misma película, en venta web, sin la cancelada; la sugerida primero. */
export function destinosDeCambio(funciones: FuncionResumen[], opcion: Pick<OpcionCancelacion, 'funcion_id' | 'funcion_sugerida_id'>) {
  const validas = funciones.filter((f) => f.id !== opcion.funcion_id && f.venta_web_abierta)
  const sugerida = validas.filter((f) => f.id === opcion.funcion_sugerida_id)
  return [...sugerida, ...validas.filter((f) => f.id !== opcion.funcion_sugerida_id)]
}

/** Sedes con destinos (la de la función cancelada primero) y, para una sede, sus días ("AAAA-MM-DD" de Lima). */
export function sedesYDias(destinos: FuncionResumen[], sedeCancelada: string | null, sedeId: string | null) {
  const sedes = [...new Map(destinos.map((f) => [f.sede.id, f.sede])).values()].sort(
    (a, b) => Number(b.id === sedeCancelada) - Number(a.id === sedeCancelada) || a.nombre.localeCompare(b.nombre, 'es'),
  )
  const sede = sedes.find((s) => s.id === sedeId) ?? sedes[0] ?? null
  const deSede = destinos.filter((f) => f.sede.id === sede?.id)
  const dias = [...new Set(deSede.map((f) => fechaLima(f.inicia_en)))].sort()
  return { sedes, sede, deSede, dias }
}
