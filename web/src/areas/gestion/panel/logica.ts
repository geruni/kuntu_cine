// Lógica del panel de gerencia (RF-GER-12; E07 §14; dudas 346 a 350), sin React ni red.
// Nada pasa por float: los montos se suman en céntimos enteros, las entradas esperadas ("35.3") en
// décimas enteras y la ocupación ("0.027") se lleva a porcentaje operando en milésimas enteras.
import type { Panel } from '../../../api/tipos'
import { aCentimos, fechaLima, solesDeCentimos } from '../../../componentes/formatos'

const DIA_MS = 86_400_000
const mediodia = (fecha: string) => Date.parse(`${fecha}T12:00:00-05:00`)
/** "AAAA-MM-DD" + n días (de Lima). */
export const sumarDias = (fecha: string, n: number) => fechaLima(new Date(mediodia(fecha) + n * DIA_MS))

// --- Rango -------------------------------------------------------------------------------------

/** Día de la semana de una fecha de Lima: 0 = domingo … 4 = jueves. */
export function diaSemana(fecha: string): number {
  return new Date(mediodia(fecha)).getUTCDay()
}

/** El jueves que abre la semana de cine (jueves a miércoles) que contiene esa fecha. */
export function juevesDe(fecha: string): string {
  return sumarDias(fecha, -((diaSemana(fecha) - 4 + 7) % 7))
}

/**
 * La semana de cine **siguiente** a la de hoy (duda 342): es la que tiene pronóstico en la semilla
 * y la que el panel propone por omisión.
 */
export function semanaSiguiente(ahora: Date): { desde: string; hasta: string } {
  const desde = sumarDias(juevesDe(fechaLima(ahora)), 7)
  return { desde, hasta: sumarDias(desde, 6) }
}

/** La semana de cine en curso (jueves a miércoles). */
export function semanaActual(ahora: Date): { desde: string; hasta: string } {
  const desde = juevesDe(fechaLima(ahora))
  return { desde, hasta: sumarDias(desde, 6) }
}

/** Los días de `desde` a `hasta`, los dos incluidos ("AAAA-MM-DD"). */
export function diasDelRango(desde: string, hasta: string): string[] {
  const dias: string[] = []
  for (let d = desde; d <= hasta; d = sumarDias(d, 1)) dias.push(d)
  return dias
}

/**
 * Tope del rango en la pantalla: un panel sin filtros con la semilla pesa ≈ 533 KB (duda 350) y E07
 * no lo pagina. Con 62 días (dos meses) la respuesta sigue siendo razonable.
 */
export const MAX_DIAS_PANEL = 62

const FECHA = /^\d{4}-\d{2}-\d{2}$/

/** El error del rango en palabras, o `null` si se puede pedir. El panel siempre pide un rango. */
export function errorDeRango(desde: string, hasta: string): string | null {
  if (!FECHA.test(desde) || !FECHA.test(hasta)) return 'Elige las dos fechas: desde y hasta.'
  if (desde > hasta) return 'La fecha "desde" debe ser anterior o igual a "hasta".'
  if (diasDelRango(desde, hasta).length > MAX_DIAS_PANEL) {
    return `Elige como máximo ${MAX_DIAS_PANEL} días; para periodos más largos usa los reportes en CSV.`
  }
  return null
}

// --- Cifras -------------------------------------------------------------------------------------

/** "0.027" (fracción de E07, 3 decimales) → "2.7 %". En milésimas enteras: 27 ‰ = 2,7 %. */
export function porcentaje(fraccion: string): string {
  const m = /^(\d+)(?:\.(\d{1,3}))?$/.exec(fraccion.trim())
  if (!m) return '—'
  const milesimas = Number(m[1]) * 1000 + Number((m[2] ?? '').padEnd(3, '0'))
  return `${Math.trunc(milesimas / 10)}.${milesimas % 10} %`
}

/** "0.027" → 27 (milésimas enteras), para dibujar barras. */
export function milesimas(fraccion: string): number {
  const m = /^(\d+)(?:\.(\d{1,3}))?$/.exec(fraccion.trim())
  return m ? Number(m[1]) * 1000 + Number((m[2] ?? '').padEnd(3, '0')) : 0
}

/** "35.3" o "-4.7" (texto de E07 con un decimal) → décimas enteras: 353, -47. */
export function decimas(texto: string): number {
  const m = /^(-?)(\d+)(?:\.(\d))?\d*$/.exec(texto.trim())
  if (!m) return 0
  const valor = Number(m[2]) * 10 + Number(m[3] ?? '0')
  return m[1] ? -valor : valor
}

/** Décimas enteras → "35.3"; con `signo`, "+3.0" / "-4.7". */
export function textoDecimas(d: number, { signo = false } = {}): string {
  const abs = Math.abs(d)
  const texto = `${Math.trunc(abs / 10)}.${abs % 10}`
  if (d < 0) return `-${texto}`
  return signo ? `+${texto}` : texto
}

/** Ancho de una barra en % entero del mayor valor (0 si no hay nada). Solo para dibujar. */
export function anchoBarra(valor: number, mayor: number): number {
  if (mayor <= 0 || valor <= 0) return 0
  return Math.max(1, Math.round((valor * 100) / mayor))
}

// --- Partes del panel ---------------------------------------------------------------------------

export interface DiaVentas {
  fecha: string
  compras: number
  entradas: number
  centimos: number
}

/** `ventas_por_dia` solo trae los días con ventas: se rellenan con cero los del rango que faltan. */
export function rellenarDias(ventas: Panel['ventas_por_dia'], desde: string, hasta: string): DiaVentas[] {
  const porFecha = new Map(ventas.map((v) => [v.fecha, v]))
  return diasDelRango(desde, hasta).map((fecha) => {
    const v = porFecha.get(fecha)
    return v
      ? { fecha, compras: v.compras, entradas: v.entradas, centimos: aCentimos(v.total) }
      : { fecha, compras: 0, entradas: 0, centimos: 0 }
  })
}

export function totalesVentas(dias: DiaVentas[]) {
  return dias.reduce(
    (t, d) => ({ compras: t.compras + d.compras, entradas: t.entradas + d.entradas, centimos: t.centimos + d.centimos }),
    { compras: 0, entradas: 0, centimos: 0 },
  )
}

/** Un monto en céntimos enteros como "S/ 1,234.50". */
export const enSoles = (centimos: number) => solesDeCentimos(centimos)

/** Ocupación de todas las sedes juntas: vendidas / capacidad, en milésimas (redondeo hacia arriba en el empate, como el servidor). */
export function ocupacionTotal(sedes: Panel['ocupacion_por_sede']): { vendidas: number; capacidad: number; fraccion: string } {
  const vendidas = sedes.reduce((s, x) => s + x.vendidas, 0)
  const capacidad = sedes.reduce((s, x) => s + x.capacidad, 0)
  if (capacidad === 0) return { vendidas, capacidad, fraccion: '0.000' }
  // milésimas = round(vendidas * 1000 / capacidad), en enteros: (2·v·1000 + c) div (2·c).
  const mil = Math.floor((2 * vendidas * 1000 + capacidad) / (2 * capacidad))
  return { vendidas, capacidad, fraccion: `${Math.trunc(mil / 1000)}.${String(mil % 1000).padStart(3, '0')}` }
}

export interface DiaPronostico {
  fecha: string
  funciones: number
  esperadasDecimas: number
  vendidas: number
}

/** `pronostico_vs_real` agrupado por día de la función (Lima), para no dibujar 1 465 filas. */
export function pronosticoPorDia(items: Panel['pronostico_vs_real']['items']): DiaPronostico[] {
  const dias = new Map<string, DiaPronostico>()
  for (const f of items) {
    const fecha = fechaLima(f.inicia_en)
    const d = dias.get(fecha) ?? { fecha, funciones: 0, esperadasDecimas: 0, vendidas: 0 }
    d.funciones += 1
    d.esperadasDecimas += decimas(f.entradas_esperadas)
    d.vendidas += f.entradas_vendidas
    dias.set(fecha, d)
  }
  return [...dias.values()].sort((a, b) => a.fecha.localeCompare(b.fecha))
}

/** Las funciones donde más se equivocó el pronóstico (por la diferencia absoluta). */
export function mayoresDiferencias(items: Panel['pronostico_vs_real']['items'], n = 8) {
  return [...items].sort((a, b) => Math.abs(decimas(b.diferencia)) - Math.abs(decimas(a.diferencia))).slice(0, n)
}

/** Las corridas que no le ganan a la línea base (E09 §15.3 paso 4: el panel lo señala). */
export function corridasSinSuperar(corridas: Panel['pronostico_vs_real']['corridas']) {
  return corridas.filter((c) => c.supera_linea_base === false)
}

const MEDIOS: Record<string, string> = { yape: 'Yape', tarjeta: 'Tarjeta', efectivo: 'Efectivo' }
export const nombreMedio = (medio: string) => MEDIOS[medio] ?? medio

const TIPOS: Record<string, string> = { nino: 'Niño', adulto_mayor: 'Adulto mayor', conadis: 'CONADIS' }
/** "adulto" → "Adulto", "adulto_mayor" → "Adulto mayor". */
export function nombreTipoEntrada(codigo: string): string {
  if (TIPOS[codigo]) return TIPOS[codigo]
  const t = codigo.replace(/_/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}
