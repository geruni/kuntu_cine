// Formatos de RNF-USA-05 (E12 §1): montos como "S/ 18.50" y fechas en hora de Lima,
// "jue 19 nov · 7:30 p. m.", sin importar la zona horaria del navegador.

export const ZONA = 'America/Lima'
const LOCAL = 'es-PE'

/**
 * "18.5" o "1234.50" → "S/ 18.50", "S/ 1,234.50". Trabaja sobre el texto decimal de la API:
 * el dinero nunca pasa por un float (CLAUDE.md). Da el mismo resultado que
 * Intl.NumberFormat('es-PE', {style: 'currency', currency: 'PEN'}).
 */
export function soles(monto: string): string {
  const m = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(monto.trim())
  if (!m) throw new Error(`monto invalido: ${monto}`)
  const [, signo, enteros = '0', decimales = ''] = m
  const miles = enteros.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return `${signo}S/ ${miles}.${decimales.padEnd(2, '0')}`
}

/** Céntimos enteros (`*_centimos`) → "S/ 18.50". */
export function solesDeCentimos(centimos: number): string {
  if (!Number.isInteger(centimos)) throw new Error('los centimos deben ser enteros')
  const signo = centimos < 0 ? '-' : ''
  const abs = Math.abs(centimos)
  return soles(`${signo}${Math.trunc(abs / 100)}.${String(abs % 100).padStart(2, '0')}`)
}

// Intl usa espacios finos o duros entre la hora y "p. m."; se dejan espacios normales para que
// el texto sea el mismo en todos los navegadores.
const espacios = (texto: string) => texto.replace(/[\u00a0\u202f]/g, ' ')
const sinPuntos = (texto: string) => texto.replace(/[.,]/g, '').trim()

const fmtHora = new Intl.DateTimeFormat(LOCAL, { timeZone: ZONA, hour: 'numeric', minute: '2-digit', hour12: true })
const fmtDia = new Intl.DateTimeFormat(LOCAL, { timeZone: ZONA, weekday: 'short', day: 'numeric', month: 'short' })
const fmtFecha = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' })

const comoFecha = (instante: string | Date) => (typeof instante === 'string' ? new Date(instante) : instante)

/** "7:30 p. m." en hora de Lima. */
export function hora(instante: string | Date): string {
  return espacios(fmtHora.format(comoFecha(instante)))
}

/** "jue 19 nov" en hora de Lima. */
export function dia(instante: string | Date): string {
  const partes = fmtDia.formatToParts(comoFecha(instante))
  const valor = (tipo: Intl.DateTimeFormatPartTypes) => sinPuntos(partes.find((p) => p.type === tipo)?.value ?? '')
  return `${valor('weekday')} ${valor('day')} ${valor('month')}`
}

/** "jue 19 nov · 7:30 p. m." en hora de Lima. */
export function diaYHora(instante: string | Date): string {
  return `${dia(instante)} · ${hora(instante)}`
}

/** Fecha calendario de Lima, "AAAA-MM-DD", para los parámetros `fecha` de la API. */
export function fechaLima(instante: string | Date): string {
  return fmtFecha.format(comoFecha(instante))
}

/** "AAAA-MM-DD" (día de Lima) → "jue 19 nov". Se toma el mediodía de Lima para no cruzar de día. */
export function diaDeFecha(fecha: string): string {
  return dia(new Date(`${fecha}T12:00:00-05:00`))
}

/** Los próximos `n` días de Lima a partir de `desde`, como "AAAA-MM-DD". */
export function proximosDias(desde: Date, n: number): string[] {
  const hoy = fechaLima(desde)
  const base = new Date(`${hoy}T12:00:00-05:00`).getTime()
  return Array.from({ length: n }, (_, i) => fechaLima(new Date(base + i * 86_400_000)))
}

/** 124 → "2 h 4 min". */
export function duracion(minutos: number): string {
  const h = Math.floor(minutos / 60)
  const m = minutos % 60
  if (h === 0) return `${m} min`
  return m === 0 ? `${h} h` : `${h} h ${m} min`
}

const IDIOMAS: Record<string, string> = { doblada: 'Doblada', subtitulada: 'Subtitulada', original: 'Versión original' }

export function idioma(codigo: string): string {
  return IDIOMAS[codigo] ?? codigo
}

/** "18.50" → 1850. Para comparar montos de la API sin pasar por float. */
export function aCentimos(monto: string): number {
  const m = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(monto.trim())
  if (!m) throw new Error(`monto invalido: ${monto}`)
  const valor = Number(m[2]) * 100 + Number((m[3] ?? '').padEnd(2, '0'))
  return m[1] ? -valor : valor
}

/** El menor de varios montos de la API, o null si no hay ninguno. */
export function menorMonto(montos: (string | null | undefined)[]): string | null {
  let menor: string | null = null
  for (const m of montos) {
    if (m && (menor === null || aCentimos(m) < aCentimos(menor))) menor = m
  }
  return menor
}

export function capitalizar(texto: string): string {
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}
