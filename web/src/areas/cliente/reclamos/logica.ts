// Lógica del Libro de Reclamaciones (RF-CLI-22; E07 §10.1), sin React ni red, para probarla con
// Vitest. La web solo revisa lo obligatorio y la forma de cada dato para avisar antes de enviar; el
// servidor vuelve a validar todo (y su respuesta `VALIDACION` se muestra junto a cada campo).
import { ErrorApi } from '../../../api/cliente'

export interface HojaReclamo {
  tipo: '' | 'reclamo' | 'queja'
  sede_id: string
  nombre: string
  doc_tipo: 'dni' | 'ce' | 'pasaporte' | 'ruc'
  doc_numero: string
  domicilio: string
  telefono: string
  correo: string
  es_menor: boolean
  apoderado_nombre: string
  bien_tipo: '' | 'producto' | 'servicio'
  monto_reclamado: string
  codigo_compra: string
  descripcion: string
  pedido: string
}

export type CampoHoja = keyof HojaReclamo

export const HOJA_VACIA: HojaReclamo = {
  tipo: '',
  sede_id: '',
  nombre: '',
  doc_tipo: 'dni',
  doc_numero: '',
  domicilio: '',
  telefono: '',
  correo: '',
  es_menor: false,
  apoderado_nombre: '',
  bien_tipo: '',
  monto_reclamado: '',
  codigo_compra: '',
  descripcion: '',
  pedido: '',
}

/** Nombre de cada campo en el resumen de errores (E12 §5, 3.3.1). */
export const NOMBRE_CAMPO: Record<CampoHoja, string> = {
  tipo: 'Reclamo o queja',
  sede_id: 'Sede',
  nombre: 'Nombre completo',
  doc_tipo: 'Tipo de documento',
  doc_numero: 'Número de documento',
  domicilio: 'Domicilio',
  telefono: 'Teléfono',
  correo: 'Correo electrónico',
  es_menor: 'Menor de edad',
  apoderado_nombre: 'Nombre del padre, madre o apoderado',
  bien_tipo: 'Producto o servicio',
  monto_reclamado: 'Monto reclamado',
  codigo_compra: 'Código de compra',
  descripcion: 'Detalle de lo ocurrido',
  pedido: 'Pedido del consumidor',
}

/** Formas de documento de E06 §11 (las mismas que valida el servidor). */
const FORMATO_DOC: Record<HojaReclamo['doc_tipo'], { patron: RegExp; ayuda: string }> = {
  dni: { patron: /^\d{8}$/, ayuda: 'El DNI tiene 8 cifras.' },
  ce: { patron: /^[A-Za-z0-9]{8,12}$/, ayuda: 'El carné de extranjería tiene de 8 a 12 letras o cifras.' },
  pasaporte: { patron: /^[A-Za-z0-9]{6,12}$/, ayuda: 'El pasaporte tiene de 6 a 12 letras o cifras.' },
  ruc: { patron: /^\d{11}$/, ayuda: 'El RUC tiene 11 cifras.' },
}

/** "18", "18,5" o "S/ 18.50" → "18.50"; vacío → `null`; mal escrito → `undefined`. Sin float. */
export function montoReclamado(texto: string): string | null | undefined {
  const t = texto.trim().replace(/^S\/\s*/i, '').replace(',', '.')
  if (t === '') return null
  const m = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(t)
  if (!m) return undefined
  const valor = `${m[1]!.replace(/^0+(?=\d)/, '')}.${(m[2] ?? '').padEnd(2, '0')}`
  return /^0+\.00$/.test(valor) ? undefined : valor
}

const OBLIGATORIOS: CampoHoja[] = [
  'tipo',
  'sede_id',
  'nombre',
  'doc_numero',
  'domicilio',
  'correo',
  'bien_tipo',
  'descripcion',
  'pedido',
]

/** Errores por campo antes de enviar. Vacío = se puede enviar. */
export function revisarHoja(h: HojaReclamo): Partial<Record<CampoHoja, string>> {
  const errores: Partial<Record<CampoHoja, string>> = {}
  for (const c of OBLIGATORIOS) {
    const valor = h[c]
    if (typeof valor === 'string' && valor.trim() === '') errores[c] = 'Este dato es obligatorio.'
  }
  if (h.es_menor && h.apoderado_nombre.trim() === '') {
    errores.apoderado_nombre = 'Es obligatorio si quien reclama es menor de edad.'
  }
  const doc = h.doc_numero.trim()
  if (doc && !FORMATO_DOC[h.doc_tipo].patron.test(doc)) errores.doc_numero = FORMATO_DOC[h.doc_tipo].ayuda
  const correo = h.correo.trim()
  if (correo && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(correo)) errores.correo = 'Escribe un correo válido, como nombre@correo.com.'
  if (h.telefono.trim() && !/^\+?[0-9 ]{6,20}$/.test(h.telefono.trim())) {
    errores.telefono = 'Escribe solo números (puede empezar con +).'
  }
  if (montoReclamado(h.monto_reclamado) === undefined) {
    errores.monto_reclamado = 'Escribe el monto como 18.50, mayor que cero.'
  }
  return errores
}

/** El cuerpo de `POST /reclamos` (E07 §10.1). Los opcionales en blanco no se envían. */
export function cuerpoReclamo(h: HojaReclamo) {
  const opcional = (t: string) => (t.trim() === '' ? null : t.trim())
  return {
    tipo: h.tipo as 'reclamo' | 'queja',
    sede_id: h.sede_id,
    nombre: h.nombre.trim(),
    doc_tipo: h.doc_tipo,
    doc_numero: h.doc_numero.trim(),
    domicilio: h.domicilio.trim(),
    telefono: opcional(h.telefono),
    correo: h.correo.trim(),
    es_menor: h.es_menor,
    apoderado_nombre: h.es_menor ? opcional(h.apoderado_nombre) : null,
    bien_tipo: h.bien_tipo as 'producto' | 'servicio',
    monto_reclamado: montoReclamado(h.monto_reclamado) ?? null,
    descripcion: h.descripcion.trim(),
    pedido: h.pedido.trim(),
    codigo_compra: opcional(h.codigo_compra)?.toUpperCase() ?? null,
  }
}

/** `VALIDACION` del servidor (`datos.errores[].campo`) → errores por campo de la hoja. */
export function erroresDelServidor(error: unknown): Partial<Record<CampoHoja, string>> {
  if (!(error instanceof ErrorApi) || error.codigo !== 'VALIDACION') return {}
  const errores = Array.isArray(error.datos.errores) ? (error.datos.errores as { campo?: unknown }[]) : []
  const salida: Partial<Record<CampoHoja, string>> = {}
  for (const e of errores) {
    const campo = typeof e.campo === 'string' ? e.campo.split('.').pop() : undefined
    if (campo && campo in NOMBRE_CAMPO) salida[campo as CampoHoja] = 'Revisa este dato.'
  }
  return salida
}

/**
 * El código de seguimiento distingue mayúsculas y se dicta en grupos (duda 321): se pasa a
 * mayúsculas y se quitan espacios; los guiones se conservan (el servidor los ignora).
 */
export function normalizarCodigoSeguimiento(texto: string): string {
  return texto.replace(/\s+/g, '').toUpperCase()
}

/** "lr-2026-000012 " → "LR-2026-000012". */
export function normalizarNumeroReclamo(texto: string): string {
  return texto.trim().toUpperCase()
}

export const numeroReclamoValido = (numero: string) => /^LR-\d{4}-\d{6}$/.test(numero)

export const ESTADO_RECLAMO: Record<string, string> = {
  registrado: 'Registrado: aún no lo atienden',
  en_atencion: 'En atención',
  respondido: 'Respondido',
}
