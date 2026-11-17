// Lógica compartida de las pantallas de gestión (T-045), sin React ni red: así se prueba con Vitest.
// La web no calcula precios, ajustes ni montos: solo da forma a lo que escribe la persona (texto con
// dos decimales, E07 §1) y muestra lo que responde el servidor (E12 §1.5). Las reglas (múltiplo de
// 0,50, piso ≤ monto ≤ techo, rangos de E09 §2.5) las valida el servidor.
import { ErrorApi } from '../../../api/cliente'

/** Una cifra decimal escrita a mano: admite coma o punto y el signo menos tipográfico. */
function limpiar(texto: string): string {
  return texto.trim().replace(/\s+/g, '').replace(',', '.').replace(/^[−–]/, '-')
}

/**
 * Monto de la persona → texto de la API ("24" → "24.00", "18,5" → "18.50"). `null` si no tiene la
 * forma `^\d{1,7}\.\d{2}$` (E07 §1). Nunca pasa por un float.
 */
export function normalizarMonto(texto: string): string | null {
  const m = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(limpiar(texto))
  if (!m) return null
  const enteros = m[1]!.replace(/^0+(?=\d)/, '')
  return `${enteros}.${(m[2] ?? '').padEnd(2, '0')}`
}

/** Porcentaje con signo ("-30" → "-30.00"), para `ajuste_pct`, `tope_descuento_pct` y `descuento_pct`. */
export function normalizarPorcentaje(texto: string, { conSigno = true } = {}): string | null {
  const m = /^(-?)(\d{1,3})(?:\.(\d{1,2}))?$/.exec(limpiar(texto))
  if (!m || (m[1] && !conSigno)) return null
  const enteros = m[2]!.replace(/^0+(?=\d)/, '')
  const valor = `${enteros}.${(m[3] ?? '').padEnd(2, '0')}`
  return m[1] && valor !== '0.00' ? `-${valor}` : valor
}

/** Ocupación entre 0 y 1 con hasta 2 decimales ("0,4" → "0.40"). Vacío → `null` (la condición no restringe). */
export function normalizarOcupacion(texto: string): string | null | undefined {
  const t = limpiar(texto)
  if (t === '') return null
  const m = /^(0|1)(?:\.(\d{1,2}))?$/.exec(t)
  if (!m) return undefined
  const valor = `${m[1]}.${(m[2] ?? '').padEnd(2, '0')}`
  return m[1] === '1' && valor !== '1.00' ? undefined : valor
}

/** Entero dentro de un rango (parámetros, ritmo, límites de preventa). */
export function normalizarEntero(texto: string, minimo?: number | null, maximo?: number | null): number | null {
  const t = texto.trim()
  if (!/^-?\d{1,10}$/.test(t)) return null
  const n = Number(t)
  if (minimo != null && n < minimo) return null
  if (maximo != null && n > maximo) return null
  return n
}

/** Rango de un parámetro, en palabras (E02 §10). */
export function rangoDe(p: { minimo: number | null; maximo: number | null }): string {
  if (p.minimo !== null && p.maximo !== null) return `de ${p.minimo} a ${p.maximo}`
  if (p.minimo !== null) return `desde ${p.minimo}`
  if (p.maximo !== null) return `hasta ${p.maximo}`
  return 'sin límites'
}

// --- Fechas: campos `datetime-local` en hora de Lima -----------------------------------------

const partesLima = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Lima',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

/**
 * Un instante → "AAAA-MM-DDTHH:MM" en hora de Lima (el valor de un `<input type="datetime-local">`).
 * Con `segundos`, "AAAA-MM-DDTHH:MM:SS": una vigencia propuesta "desde ahora" no debe quedar antes
 * del instante en que empezó la versión vigente (E09 §2.6 compara con la que rige en esa fecha).
 */
export function aLocalLima(instante: Date | string, { segundos = false } = {}): string {
  const d = typeof instante === 'string' ? new Date(instante) : instante
  const p = Object.fromEntries(partesLima.formatToParts(d).map((x) => [x.type, x.value]))
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}${segundos ? `:${p.second}` : ''}`
}

/**
 * "AAAA-MM-DDTHH:MM" escrito en hora de Lima → ISO 8601 con zona. Perú no cambia la hora en verano
 * desde 1994: la zona es siempre −05:00, así que no depende de la zona del navegador.
 */
export function desdeLocalLima(valor: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(valor)) return null
  const iso = `${valor.length === 16 ? `${valor}:00` : valor}-05:00`
  return Number.isNaN(Date.parse(iso)) ? null : iso
}

// --- Estados (E05 y estados auxiliares), en palabras --------------------------------------------

export const ESTADO_VERSION: Record<string, string> = {
  borrador: 'Borrador',
  pendiente_aprobacion: 'Pendiente de aprobación',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
}

export const ESTADO_SOLICITUD: Record<string, string> = {
  pendiente: 'Pendiente',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
  cancelada: 'Cancelada',
}

export const ESTADO_PREVENTA: Record<string, string> = {
  programada: 'Programada',
  abierta: 'Abierta',
  agotada: 'Agotada',
  cerrada: 'Cerrada',
}

export const ESTADO_CORTESIA: Record<string, string> = {
  pendiente_aprobacion: 'Pendiente de aprobación',
  emitida: 'Emitida',
  rechazada: 'Rechazada',
}

export const ESTADO_FUNCION: Record<string, string> = {
  programada: 'Programada',
  en_venta: 'En venta',
  en_preventa: 'En preventa',
  en_curso: 'En curso',
  finalizada: 'Finalizada',
  cancelada: 'Cancelada',
}

export const textoEstado = (tabla: Record<string, string>, estado: string) => tabla[estado] ?? estado

/** Qué se puede hacer con una función según su estado (E05 §2.4): solo para ofrecer el botón. */
export function accionesDeFuncion(estado: string) {
  const viva = estado === 'programada' || estado === 'en_venta' || estado === 'en_preventa'
  return { cancelar: viva, reprogramar: viva, bloquear: viva, editar: estado === 'programada' }
}

// --- Errores de campo -----------------------------------------------------------------------

/**
 * `datos.errores` de `VALIDACION` o `PRECIO_INVALIDO` (E07 §2; E09 §2.5) por campo. El texto del
 * servidor es para personas pero va sin tildes; se reescribe según lo que dice, y si no se reconoce
 * queda "Revisa este dato". Lo que no es de un campo concreto va en `generales`.
 */
export function erroresDeVersion(error: unknown): { porCampo: Record<string, string>; generales: string[] } {
  const porCampo: Record<string, string> = {}
  const generales: string[] = []
  if (!(error instanceof ErrorApi) || !['VALIDACION', 'PRECIO_INVALIDO'].includes(error.codigo)) {
    return { porCampo, generales }
  }
  const errores = Array.isArray(error.datos.errores) ? (error.datos.errores as { campo?: unknown; mensaje?: unknown }[]) : []
  for (const e of errores) {
    const campo = typeof e.campo === 'string' ? e.campo : ''
    const mensaje = typeof e.mensaje === 'string' ? e.mensaje : ''
    const texto = textoDeCampo(campo, mensaje)
    if (/^(precios_base|reglas)\[\d+\]/.test(campo) || campo.startsWith('tope') || campo === 'nota') {
      porCampo[campo] = porCampo[campo] ? `${porCampo[campo]} ${texto}` : texto
    } else {
      generales.push(texto)
    }
  }
  return { porCampo, generales }
}

function textoDeCampo(campo: string, mensaje: string): string {
  const m = mensaje.toLowerCase()
  if (m.includes('multiplo')) return 'Debe ser múltiplo de S/ 0.50.'
  if (m.includes('piso minimo')) return 'El piso mínimo es S/ 0.50.'
  if (m.includes('piso ≤ monto') || m.includes('piso <= monto')) return 'Debe cumplirse piso ≤ monto ≤ techo.'
  if (m.includes('quedaria en 0')) return 'Con el mayor descuento de un tipo de entrada, este piso daría un precio de S/ 0: súbelo.'
  if (m.includes('repetida')) return 'Esta combinación de sede, formato y clase está repetida.'
  if (campo === 'precios_base' && m.startsWith('falta'))
    return 'Falta el precio base de una sede, formato y clase que existe en las salas (2D regular, 3D o prime).'
  if (campo.endsWith('ajuste_pct')) return 'El ajuste va entre −100 % (sin llegar) y 200 %, y no puede ser 0.'
  if (campo.includes('condiciones')) return 'Revisa esta condición (días del 1 al 7, mínimo ≤ máximo, ocupación entre 0 y 1).'
  return 'Revisa este dato.'
}

/** El aria-label de un control empieza con su texto visible (WCAG 2.5.3): "Monto, Los Olivos 2D regular". */
export const etiquetaCon = (visible: string, contexto: string) => `${visible}, ${contexto}`
