// Cómo se presenta cada parámetro (E02 §10): nombre legible, grupo, unidad y qué controla. Es solo
// presentación: el valor, el mínimo, el máximo y la descripción oficial vienen de la API, y el rango
// lo vuelve a revisar el servidor. Un parámetro que no esté aquí se muestra igual, con su descripción
// y la unidad que se deduce del sufijo de la clave.
import { duracion, solesDeCentimos } from '../../../componentes/formatos'

export const GRUPOS_PARAMETROS = [
  'Compra y apartado',
  'Pagos',
  'Fila virtual y preventa',
  'Programación de funciones',
  'Puerta y aforo',
  'Cancelaciones, reembolsos y reventa',
  'Precios y cortesías',
  'Seguridad',
  'Cuentas y reclamos',
  'Otros',
] as const
export type GrupoParametro = (typeof GRUPOS_PARAMETROS)[number]

export type Unidad = 'seg' | 'min' | 'h' | 'dias' | 'dias_habiles' | 'pct' | 'centimos' | 'cantidad'

interface Ficha {
  titulo: string
  grupo: GrupoParametro
  ayuda: string
  /** Para cantidades: "butacas", "intentos"… */
  sufijo?: string
}

const FICHAS: Record<string, Ficha> = {
  apartado_duracion_seg: { titulo: 'Tiempo para pagar lo apartado', grupo: 'Compra y apartado', ayuda: 'Cuánto tiempo quedan reservadas las butacas mientras el cliente completa la compra. Al vencer, se liberan.' },
  max_asientos_por_compra: { titulo: 'Butacas por compra', grupo: 'Compra y apartado', ayuda: 'Máximo de butacas que se pueden apartar en una sola compra.', sufijo: 'butacas' },
  taquilla_venta_hasta_min: { titulo: 'Venta en taquilla tras el inicio', grupo: 'Compra y apartado', ayuda: 'Minutos después del inicio de la función en los que la taquilla todavía puede vender.' },
  boleta_monto_dni_centimos: { titulo: 'Monto de boleta que exige DNI', grupo: 'Compra y apartado', ayuda: 'Desde este monto, la boleta debe llevar el documento del comprador.' },

  pago_max_intentos: { titulo: 'Intentos de pago por compra', grupo: 'Pagos', ayuda: 'Cuántas veces puede intentar pagar el cliente una misma compra.', sufijo: 'intentos' },
  pago_gracia_seg: { titulo: 'Gracia para terminar un pago', grupo: 'Pagos', ayuda: 'Tiempo extra para completar un pago que ya empezó cuando el apartado está por vencer.' },
  pago_rechazos_para_bloqueo: { titulo: 'Rechazos que bloquean los pagos', grupo: 'Pagos', ayuda: 'Pagos rechazados en 30 minutos que bloquean los pagos de la cuenta.', sufijo: 'rechazos' },
  pago_bloqueo_min: { titulo: 'Duración del bloqueo de pagos', grupo: 'Pagos', ayuda: 'Tiempo que una cuenta no puede pagar después de alcanzar el límite de rechazos.' },
  yape_max_cargo_centimos: { titulo: 'Monto máximo con Yape', grupo: 'Pagos', ayuda: 'Un cobro con Yape no puede superar este monto.' },

  fila_max_activos: { titulo: 'Personas comprando a la vez', grupo: 'Fila virtual y preventa', ayuda: 'Cuántas personas pueden tener un pase activo al mismo tiempo cuando hay fila virtual.', sufijo: 'personas' },
  fila_ritmo_general_por_min: { titulo: 'Ritmo de la fila general', grupo: 'Fila virtual y preventa', ayuda: 'Personas que la fila virtual deja pasar por minuto.', sufijo: 'por minuto' },
  fila_sondeo_seg: { titulo: 'Actualización de la sala de espera', grupo: 'Fila virtual y preventa', ayuda: 'Cada cuánto la pantalla de espera consulta la posición en la fila.' },
  pase_duracion_seg: { titulo: 'Duración del pase de la fila', grupo: 'Fila virtual y preventa', ayuda: 'Tiempo que tiene una persona para comprar después de salir de la fila.' },
  preventa_max_asientos_por_cuenta: { titulo: 'Butacas por cuenta en preventa', grupo: 'Fila virtual y preventa', ayuda: 'Máximo de butacas que una cuenta puede comprar en una preventa.', sufijo: 'butacas' },

  publicidad_min: { titulo: 'Publicidad antes de la película', grupo: 'Programación de funciones', ayuda: 'Minutos de publicidad que se suman a la película al programar una función.' },
  limpieza_min: { titulo: 'Limpieza entre funciones', grupo: 'Programación de funciones', ayuda: 'Tiempo libre que queda en la sala entre una función y la siguiente.' },

  ingreso_abre_min_antes: { titulo: 'Apertura de la puerta', grupo: 'Puerta y aforo', ayuda: 'Minutos antes del inicio desde los que la puerta acepta entradas.' },
  ingreso_cierra_min_despues: { titulo: 'Cierre de la puerta', grupo: 'Puerta y aforo', ayuda: 'Minutos después del inicio hasta los que la puerta todavía acepta entradas.' },
  aforo_alerta_pct: { titulo: 'Alerta de aforo', grupo: 'Puerta y aforo', ayuda: 'Porcentaje de ocupación de una sala desde el que la pantalla de aforo avisa.' },

  reembolso_plazo_min: { titulo: 'Plazo para pedir reembolso', grupo: 'Cancelaciones, reembolsos y reventa', ayuda: 'Hasta cuántos minutos antes del inicio se puede cancelar una compra con reembolso.' },
  cancelacion_plazo_eleccion_h: { titulo: 'Plazo para elegir tras una cancelación', grupo: 'Cancelaciones, reembolsos y reventa', ayuda: 'Cuando se cancela una función, tiempo que tiene el cliente para elegir qué hacer con su compra.' },
  reventa_comision_pct: { titulo: 'Comisión de reventa', grupo: 'Cancelaciones, reembolsos y reventa', ayuda: 'Porcentaje del precio que se descuenta al revendedor.' },
  reventa_max_ofertas_por_funcion: { titulo: 'Ofertas de reventa por función', grupo: 'Cancelaciones, reembolsos y reventa', ayuda: 'Máximo de ofertas de reventa por función.', sufijo: 'ofertas' },

  cambio_precio_umbral_aprobacion_pct: { titulo: 'Cambio de precio que pide aprobación', grupo: 'Precios y cortesías', ayuda: 'Si una versión de precios cambia un precio en este porcentaje o más, otro gerente tiene que aprobarla.' },
  cortesia_cupo_pct: { titulo: 'Cupo de cortesías por función', grupo: 'Precios y cortesías', ayuda: 'Parte de la sala que, como máximo, se puede entregar en cortesías.' },
  cortesia_umbral_masiva: { titulo: 'Cortesías que cuentan como masivas', grupo: 'Precios y cortesías', ayuda: 'Una emisión con esta cantidad de cortesías o más necesita aprobación.', sufijo: 'cortesías' },

  acceso_max_intentos: { titulo: 'Intentos de acceso antes del bloqueo', grupo: 'Seguridad', ayuda: 'Intentos fallidos de ingreso que se permiten antes de bloquear el acceso.', sufijo: 'intentos' },
  acceso_bloqueo_min: { titulo: 'Duración del bloqueo de acceso', grupo: 'Seguridad', ayuda: 'Tiempo que el acceso queda bloqueado tras superar los intentos permitidos.' },
  antifraude_max_compras_hora: { titulo: 'Compras por cuenta en una hora', grupo: 'Seguridad', ayuda: 'Cuántas compras puede hacer una misma cuenta en una hora.', sufijo: 'compras' },
  limite_cuenta_por_seg: { titulo: 'Peticiones por segundo por cuenta', grupo: 'Seguridad', ayuda: 'Límite de uso de la plataforma por cuenta, para frenar abusos.', sufijo: 'por segundo' },

  cuenta_inactividad_dias: { titulo: 'Inactividad para borrar una cuenta', grupo: 'Cuentas y reclamos', ayuda: 'Días sin actividad después de los cuales una cuenta de cliente puede borrarse.' },
  reclamo_plazo_dias_habiles: { titulo: 'Plazo para responder reclamos', grupo: 'Cuentas y reclamos', ayuda: 'Días hábiles para responder un reclamo del Libro de Reclamaciones.' },
}

/** La unidad sale del sufijo de la clave (E02 §10 los nombra así). */
export function unidadDeClave(clave: string): Unidad {
  // Tasas ("por minuto", "por segundo"): son cantidades, no duraciones.
  if (/_por_(seg|min|hora)$/.test(clave)) return 'cantidad'
  if (clave.endsWith('_centimos')) return 'centimos'
  if (clave.endsWith('_pct')) return 'pct'
  if (clave.endsWith('_dias_habiles')) return 'dias_habiles'
  if (clave.endsWith('_dias')) return 'dias'
  if (clave.endsWith('_seg')) return 'seg'
  if (/_min($|_)/.test(clave)) return 'min'
  if (clave.endsWith('_h')) return 'h'
  return 'cantidad'
}

/** "Bloqueo de acceso, en minutos (RF-ADM-04)" → { texto: "Bloqueo de acceso, en minutos", ref: "RF-ADM-04" }. */
export function separarReferencia(descripcion: string): { texto: string; ref: string | null } {
  const m = /^(.*?)\s*\(([^()]+)\)\s*$/.exec(descripcion)
  return m ? { texto: m[1]!, ref: m[2]! } : { texto: descripcion, ref: null }
}

export interface Presentacion {
  titulo: string
  grupo: GrupoParametro
  ayuda: string
  unidad: Unidad
  sufijo?: string
  ref: string | null
}

/** Orden dentro del grupo: el del catálogo (de lo más usado a lo menos); lo desconocido, al final. */
export function ordenDeClave(clave: string): number {
  const i = Object.keys(FICHAS).indexOf(clave)
  return i === -1 ? Number.MAX_SAFE_INTEGER : i
}

export function presentar(p: { clave: string; descripcion: string }): Presentacion {
  const ficha = FICHAS[p.clave]
  const { texto, ref } = separarReferencia(p.descripcion)
  if (ficha) return { ...ficha, unidad: unidadDeClave(p.clave), ref }
  return { titulo: texto, grupo: 'Otros', ayuda: '', unidad: unidadDeClave(p.clave), ref }
}

/** "butacas" → "butaca"; "por minuto" se queda igual. */
const singular = (sufijo: string) => (sufijo.startsWith('por ') || !sufijo.endsWith('s') ? sufijo : sufijo.slice(0, -1))

const plural = (n: number, uno: string, varios: string) => `${n.toLocaleString('es-PE')} ${n === 1 ? uno : varios}`

/** El valor como lo lee una persona: 480 s → "8 min", 70000 céntimos → "S/ 700.00", 90 % → "90 %". */
export function valorLegible(valor: number, unidad: Unidad, sufijo?: string): string {
  switch (unidad) {
    case 'seg': {
      if (valor < 60) return `${valor} s`
      const m = Math.floor(valor / 60)
      const s = valor % 60
      return s === 0 ? duracion(m) : `${duracion(m)} ${s} s`
    }
    case 'min':
      return duracion(valor)
    case 'h':
      return valor >= 24 && valor % 24 === 0 ? plural(valor / 24, 'día', 'días') : `${valor} h`
    case 'dias':
      return valor >= 365 && valor % 365 === 0 ? plural(valor / 365, 'año', 'años') : plural(valor, 'día', 'días')
    case 'dias_habiles':
      return plural(valor, 'día hábil', 'días hábiles')
    case 'pct':
      return `${valor} %`
    case 'centimos':
      return solesDeCentimos(valor)
    case 'cantidad':
      return sufijo ? `${valor.toLocaleString('es-PE')} ${valor === 1 ? singular(sufijo) : sufijo}` : valor.toLocaleString('es-PE')
  }
}

/** El valor tal como se guarda, cuando difiere del legible: "480 s", "70000 céntimos". */
export function valorCrudo(valor: number, unidad: Unidad): string | null {
  switch (unidad) {
    case 'seg':
      return valor >= 60 ? `${valor} s` : null
    case 'min':
      return valor >= 60 ? `${valor} min` : null
    case 'h':
      return valor >= 24 && valor % 24 === 0 ? `${valor} h` : null
    case 'dias':
      return valor >= 365 && valor % 365 === 0 ? `${valor.toLocaleString('es-PE')} días` : null
    case 'centimos':
      return `${valor.toLocaleString('es-PE')} céntimos`
    default:
      return null
  }
}

/** En qué unidad se escribe el valor nuevo (la de la API). */
export const UNIDAD_ESCRITA: Record<Unidad, string> = {
  seg: 'en segundos',
  min: 'en minutos',
  h: 'en horas',
  dias: 'en días',
  dias_habiles: 'en días hábiles',
  pct: 'en %',
  centimos: 'en céntimos: S/ 1.00 = 100',
  cantidad: '',
}

/** Posición del valor dentro de su rango (0 a 1), o null si el rango no tiene tope. */
export function posicionEnRango(valor: number, minimo: number | null, maximo: number | null): number | null {
  if (maximo === null) return null
  const min = minimo ?? 0
  if (maximo <= min) return null
  return Math.min(1, Math.max(0, (valor - min) / (maximo - min)))
}

/** Sin tildes y en minúsculas, para buscar "duracion" y encontrar "Duración". */
export function normalizarBusqueda(texto: string): string {
  return texto.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}
