// Editor de versiones de precios (E07 §13.1; RF-GER-01 a 06), sin React ni red. La persona escribe
// montos y porcentajes como texto; aquí solo se les da la forma de la API (dos decimales, E07 §1) y
// se arma la versión completa para un único `PUT` (T-043: 5 escrituras/s por cuenta). Las reglas de
// E09 §2.5 (múltiplos de 0,50, piso ≤ monto ≤ techo, rangos) las valida el servidor.
import type { CondicionesRegla, PrecioBase, ReglaPrecio, RequiereAprobacion, VersionPrecios } from '../../../api/tipos'
import { fechaLima } from '../../../componentes/formatos'
import { normalizarMonto, normalizarOcupacion, normalizarPorcentaje } from '../comun/logica'

export interface FilaPrecio {
  sede_id: string
  formato: PrecioBase['formato']
  clase_precio: PrecioBase['clase_precio']
  monto: string
  piso: string
  techo: string
}

export interface FormRegla {
  /** Clave local para React; el `id` del servidor solo si la regla ya existía (E09 §2.6: se emparejan por id). */
  clave: string
  id?: string
  nombre: string
  prioridad: string
  ajuste_pct: string
  activa: boolean
  dias_semana: number[]
  hora_desde: string
  hora_hasta: string
  ocupacion_actual_min: string
  ocupacion_actual_max: string
  ocupacion_esperada_min: string
  ocupacion_esperada_max: string
  sede_ids: string[]
  formatos: string[]
  clases_precio: string[]
}

export interface FormVersion {
  nota: string
  tope_descuento_pct: string
  precios: FilaPrecio[]
  reglas: FormRegla[]
}

export const FORMATOS = ['2D', '3D'] as const
export const CLASES = ['regular', 'prime'] as const
export const DIAS = [
  { n: 1, corto: 'lun', largo: 'lunes' },
  { n: 2, corto: 'mar', largo: 'martes' },
  { n: 3, corto: 'mié', largo: 'miércoles' },
  { n: 4, corto: 'jue', largo: 'jueves' },
  { n: 5, corto: 'vie', largo: 'viernes' },
  { n: 6, corto: 'sáb', largo: 'sábado' },
  { n: 7, corto: 'dom', largo: 'domingo' },
] as const

const textoNumero = (v: number | string | null | undefined) => (v === null || v === undefined ? '' : String(v))

let siguiente = 0
const claveNueva = () => `nueva-${++siguiente}`

/**
 * La versión del servidor → el formulario. Las filas se ordenan por sede (nombre), formato y clase;
 * el `PUT` las manda en este mismo orden, así que `precios_base[i]` de un error del servidor es la
 * fila `i` de la pantalla.
 */
export function formDesdeVersion(v: VersionPrecios, nombreSede: (id: string) => string): FormVersion {
  const precios = [...v.precios_base]
    .sort(
      (a, b) =>
        nombreSede(a.sede_id).localeCompare(nombreSede(b.sede_id), 'es') ||
        a.formato.localeCompare(b.formato) ||
        a.clase_precio.localeCompare(b.clase_precio),
    )
    .map((p) => ({ ...p }))
  return {
    nota: v.nota,
    tope_descuento_pct: v.tope_descuento_pct,
    precios,
    reglas: v.reglas.map((r) => formDesdeRegla(r)),
  }
}

function formDesdeRegla(r: ReglaPrecio): FormRegla {
  const c = r.condiciones
  return {
    clave: r.id ?? claveNueva(),
    id: r.id,
    nombre: r.nombre,
    prioridad: String(r.prioridad),
    ajuste_pct: r.ajuste_pct,
    activa: r.activa,
    dias_semana: [...(c.dias_semana ?? [])],
    hora_desde: c.hora_desde ?? '',
    hora_hasta: c.hora_hasta ?? '',
    ocupacion_actual_min: textoNumero(c.ocupacion_actual_min),
    ocupacion_actual_max: textoNumero(c.ocupacion_actual_max),
    ocupacion_esperada_min: textoNumero(c.ocupacion_esperada_min),
    ocupacion_esperada_max: textoNumero(c.ocupacion_esperada_max),
    sede_ids: [...(c.sede_ids ?? [])],
    formatos: [...(c.formatos ?? [])],
    clases_precio: [...(c.clases_precio ?? [])],
  }
}

export function reglaNueva(prioridad: number): FormRegla {
  return {
    clave: claveNueva(),
    nombre: '',
    prioridad: String(prioridad),
    ajuste_pct: '',
    activa: true,
    dias_semana: [],
    hora_desde: '',
    hora_hasta: '',
    ocupacion_actual_min: '',
    ocupacion_actual_max: '',
    ocupacion_esperada_min: '',
    ocupacion_esperada_max: '',
    sede_ids: [],
    formatos: [],
    clases_precio: [],
  }
}

export type Pedido =
  | { ok: true; cuerpo: { nota: string; tope_descuento_pct: string; precios_base: PrecioBase[]; reglas: ReglaPrecio[] } }
  | { ok: false; errores: Record<string, string> }

const OCUPACIONES = ['ocupacion_actual_min', 'ocupacion_actual_max', 'ocupacion_esperada_min', 'ocupacion_esperada_max'] as const

/**
 * El formulario → el cuerpo del `PUT` (E07 §13.1). Solo revisa la forma de cada campo; los errores
 * llevan las claves del servidor (`precios_base[3].monto`, `reglas[0].ajuste_pct`) para mostrarse
 * igual vengan de aquí o de `PRECIO_INVALIDO`.
 */
export function armarPedido(f: FormVersion): Pedido {
  const errores: Record<string, string> = {}
  const tope = normalizarPorcentaje(f.tope_descuento_pct, { conSigno: false })
  if (tope === null) errores.tope_descuento_pct = 'Escribe un porcentaje entre 0 y 90, como 50 o 50.00.'
  const precios_base: PrecioBase[] = f.precios.map((p, i) => {
    const fila = { ...p }
    for (const campo of ['monto', 'piso', 'techo'] as const) {
      const valor = normalizarMonto(p[campo])
      if (valor === null) errores[`precios_base[${i}].${campo}`] = 'Escribe un monto en soles, como 18.50.'
      else fila[campo] = valor
    }
    return fila
  })
  const reglas: ReglaPrecio[] = f.reglas.map((r, i) => {
    const campo = `reglas[${i}]`
    if (!r.nombre.trim()) errores[`${campo}.nombre`] = 'Ponle un nombre a la regla.'
    const prioridad = /^\d{1,5}$/.test(r.prioridad.trim()) ? Number(r.prioridad.trim()) : null
    if (prioridad === null || prioridad > 10_000) errores[`${campo}.prioridad`] = 'Escribe un número entero de 0 a 10000.'
    const ajuste = normalizarPorcentaje(r.ajuste_pct)
    if (ajuste === null) errores[`${campo}.ajuste_pct`] = 'Escribe un porcentaje, como -30 o 15.50.'
    const condiciones: Partial<CondicionesRegla> = {
      dias_semana: r.dias_semana.length ? [...r.dias_semana].sort((a, b) => a - b) : null,
      hora_desde: r.hora_desde || null,
      hora_hasta: r.hora_hasta || null,
      sede_ids: r.sede_ids.length ? [...r.sede_ids] : null,
      formatos: r.formatos.length ? [...r.formatos] : null,
      clases_precio: r.clases_precio.length ? [...r.clases_precio] : null,
    }
    for (const o of OCUPACIONES) {
      const valor = normalizarOcupacion(r[o])
      if (valor === undefined) errores[`${campo}.condiciones.${o}`] = 'Escribe una ocupación entre 0 y 1, como 0.40.'
      // Como texto: la ocupación no pasa por un float (el servidor la lee con Decimal).
      condiciones[o] = valor ?? null
    }
    return {
      ...(r.id ? { id: r.id } : {}),
      nombre: r.nombre.trim(),
      prioridad: prioridad ?? 0,
      ajuste_pct: ajuste ?? r.ajuste_pct,
      activa: r.activa,
      condiciones,
    }
  })
  if (Object.keys(errores).length) return { ok: false, errores }
  return { ok: true, cuerpo: { nota: f.nota.trim(), tope_descuento_pct: tope!, precios_base, reglas } }
}

/** ¿Hay algo escrito que el servidor aún no tiene? Publicar exige guardar antes. */
export function hayCambios(f: FormVersion, guardado: FormVersion): boolean {
  // La clave local de cada regla no es un dato: no cuenta como cambio.
  const limpio = (x: FormVersion) =>
    JSON.stringify({ ...x, reglas: x.reglas.map((r) => Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'clave'))) })
  return limpio(f) !== limpio(guardado)
}

/** Solo un borrador o una rechazada se edita (E07 §13); solo un borrador se publica. */
export const editable = (estado: string) => estado === 'borrador' || estado === 'rechazada'
export const publicable = (estado: string) => estado === 'borrador'

export const nombreClase = (c: string) => (c === 'prime' ? 'prime' : 'regular')

/** "2D regular de la sede <uuid>" (texto del servidor) → con el nombre de la sede. */
export function conNombresDeSede(texto: string, nombreSede: (id: string) => string | undefined): string {
  return texto.replace(/de la sede ([0-9a-f-]{36})/gi, (todo, id: string) => {
    const nombre = nombreSede(id)
    return nombre ? `de ${nombre}` : todo
  })
}

/** Semana de cine que se propone simular: el próximo jueves (día de estrenos), hoy si es jueves. */
export function proximoJueves(ahora: Date): string {
  const hoy = fechaLima(ahora)
  const base = new Date(`${hoy}T12:00:00-05:00`)
  const dia = base.getUTCDay() // 0 = domingo; a mediodía de Lima la fecha UTC es la misma
  const falta = (4 - dia + 7) % 7
  return fechaLima(new Date(base.getTime() + falta * 86_400_000))
}

export function esPendiente(r: VersionPrecios | RequiereAprobacion): r is RequiereAprobacion {
  return (r as RequiereAprobacion).codigo === 'REQUIERE_APROBACION'
}

/** "+33.33 %" / "−45.00 %" para mostrar un cambio que dio el servidor. */
export function textoPorcentaje(pct: string): string {
  const t = pct.trim()
  if (t.startsWith('-')) return `−${t.slice(1)} %`
  return `${t.startsWith('+') ? '' : '+'}${t} %`
}
