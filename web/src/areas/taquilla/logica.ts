// Lógica de la taquilla (E12 §3), sin React ni red, para probarla con Vitest.
// El dinero viene de la API: aquí no se suma ni se resta ningún monto (CLAUDE.md). Los montos que
// escribe el cajero se normalizan como texto ("50" → "50.00") y solo se comparan en céntimos enteros.
import { ErrorApi } from '../../api/cliente'
import type { Compra, Entrada, FuncionResumen } from '../../api/tipos'
import { mensajeDeError } from '../../componentes/errores'
import { aCentimos, soles } from '../../componentes/formatos'
import { desenlaceDeError, type Almacen, type Desenlace } from '../cliente/compra/logica'

/** Un error que ya trae el texto para la persona (lo arma quien prepara la compra). */
export class ErrorMostrado extends Error {}

// --- montos ---------------------------------------------------------------------------------

/**
 * Lo que escribe el cajero → monto de E07 §1 ("50" → "50.00", "S/ 12,5" → "12.50").
 * `null` si está vacío; `undefined` si no es un monto válido. Nunca pasa por un float.
 */
export function normalizarMonto(texto: string): string | null | undefined {
  let limpio = texto.trim().replace(/^S\/\s*/i, '').replace(/\s/g, '')
  if (limpio === '') return null
  // "1,234.50": la coma es de miles; "12,50" (sin punto): la coma es el decimal.
  limpio = limpio.includes('.') ? limpio.replace(/,(?=\d{3}(\D|$))/g, '') : limpio.replace(',', '.')
  const m = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(limpio)
  if (!m) return undefined
  return `${String(Number(m[1]))}.${(m[2] ?? '').padEnd(2, '0')}`
}

/** Dos montos de la API (o normalizados) iguales al céntimo. */
export const montosIguales = (a: string, b: string) => aCentimos(a) === aCentimos(b)

// --- funciones del día --------------------------------------------------------------------

export const ordenarFunciones = (fs: readonly FuncionResumen[]) =>
  [...fs].sort((a, b) => Date.parse(a.inicia_en) - Date.parse(b.inicia_en) || a.sala.numero - b.sala.numero)

// --- clave de idempotencia del cobro --------------------------------------------------------

export type CuerpoCobro = { medio: 'efectivo'; monto_recibido: string } | { medio: 'yape' | 'tarjeta'; token: string }

/**
 * El cobro de una compra, en sessionStorage como en el paso 4 de la web (T-028). Una clave por
 * compra, que se reutiliza en cada reintento; el cuerpo enviado va con ella para repetir **lo
 * mismo** (con un token ya usado) si no se supo el resultado. Solo un rechazo trae clave nueva.
 * No se guarda nada personal: ni el correo de entrega ni datos del medio.
 */
export interface CobroPendiente {
  clave: string
  cuerpo?: CuerpoCobro
}

const claveCobro = (compraId: string) => `kc-taquilla-cobro:${compraId}`

function leer(a: Almacen, compraId: string): CobroPendiente | null {
  try {
    const texto = a.getItem(claveCobro(compraId))
    const v = texto ? (JSON.parse(texto) as CobroPendiente) : null
    return v && typeof v.clave === 'string' && v.clave ? v : null
  } catch {
    return null
  }
}

function escribir(a: Almacen, compraId: string, v: CobroPendiente): CobroPendiente {
  try {
    a.setItem(claveCobro(compraId), JSON.stringify(v))
  } catch {
    // Sin almacenamiento: el cobro sigue, solo no sobrevive a una recarga.
  }
  return v
}

export function cobroPendiente(a: Almacen, compraId: string, nuevaClave: () => string): CobroPendiente {
  return leer(a, compraId) ?? escribir(a, compraId, { clave: nuevaClave() })
}

export const fijarCuerpo = (a: Almacen, compraId: string, p: CobroPendiente, cuerpo: CuerpoCobro) =>
  escribir(a, compraId, { clave: p.clave, cuerpo })

/** La misma clave sin cuerpo: el servidor no registró ningún intento (`VALIDACION`). */
export const soltarCuerpo = (a: Almacen, compraId: string, p: CobroPendiente) => escribir(a, compraId, { clave: p.clave })

/** Tras un rechazo: clave nueva (E07 §6.3, "puede reintentar con otra Idempotency-Key"). */
export const renovarCobro = (a: Almacen, compraId: string, nuevaClave: () => string) =>
  escribir(a, compraId, { clave: nuevaClave() })

export function olvidarCobro(a: Almacen, compraId: string): void {
  try {
    a.removeItem(claveCobro(compraId))
  } catch {
    // Nada que borrar.
  }
}

/**
 * Token que se puede repetir: si el último envío con esta clave fue con el mismo medio de
 * tarjeta o Yape y no se supo el resultado, se manda el mismo token (si no, el servidor
 * respondería `IDEMPOTENCIA_CONFLICTO`).
 */
export function tokenReutilizable(p: CobroPendiente, medio: 'yape' | 'tarjeta'): string | null {
  return p.cuerpo && p.cuerpo.medio === medio ? p.cuerpo.token : null
}

export type DesenlaceCobro =
  | Desenlace
  /** `VALIDACION` (p. ej. monto recibido menor al total): no se creó intento; corregir y volver a cobrar. */
  | { tipo: 'corregir'; campo: string | null }

export function desenlaceCobro(e: unknown): DesenlaceCobro {
  if (e instanceof ErrorApi && e.codigo === 'VALIDACION') {
    const errores = Array.isArray(e.datos.errores) ? (e.datos.errores as { campo?: unknown }[]) : []
    const campo = errores.find((x) => typeof x.campo === 'string')?.campo
    return { tipo: 'corregir', campo: typeof campo === 'string' ? campo : null }
  }
  return desenlaceDeError(e)
}

/** Lo que se ve tras un error del cobro (E12 §6), con el total de la compra que dio la API. */
export function mensajeCobro(d: DesenlaceCobro, e: unknown, compra: Pick<Compra, 'total' | 'vence_en'> | null): string {
  switch (d.tipo) {
    case 'corregir':
      return d.campo === 'monto_recibido' && compra
        ? `El monto recibido no alcanza el total de ${soles(compra.total)}. No se cobró nada. Corrige el monto y vuelve a cobrar.`
        : 'Revisa los datos del cobro. No se cobró nada.'
    case 'rechazo':
      return mensajeDeError(e, {
        reintentable: d.reintentable,
        motivoPago: d.motivo,
        ...(d.reintentable ? { intentosRestantes: d.intentosRestantes, apartadoHasta: compra?.vence_en } : {}),
      })
    case 'misma_clave':
      return 'No sabemos si el cobro llegó. Los asientos siguen apartados. Vuelve a presionar «Cobrar»: se repite la misma operación y nunca se cobra dos veces.'
    case 'en_curso':
      return 'El cobro anterior todavía se está registrando. Espera un segundo y vuelve a presionar «Cobrar».'
    case 'vencido':
      return mensajeDeError(new ErrorApi(410, 'APARTADO_VENCIDO', null, {}))
    case 'datos':
      return 'La pasarela no aceptó los datos del medio de pago. No se cobró nada. Revísalos con el cliente.'
    case 'ver_compra':
      return 'Esta compra cambió mientras cobrabas. Revisa su estado antes de volver a cobrar.'
    case 'otro':
      return mensajeDeError(e)
  }
}

// --- atajos de teclado ----------------------------------------------------------------------

export type AccionAtajo = 'funcion' | 'asientos' | 'monto' | 'cobrar' | 'buscar'

/**
 * Teclas de función, sin modificadores: no se usan para escribir, así que no chocan con los campos
 * ni con el mapa (flechas, Inicio, Fin, Espacio, Enter). Solo mueven el foco o pulsan un botón que
 * está en el orden de tabulación; no cambian ese orden. Se evitan F1 (ayuda), F3 (buscar en la
 * página), F5 (recargar), F6 (barra de direcciones), F10 (menú), F11 y F12.
 */
export const ATAJOS: readonly { tecla: string; accion: AccionAtajo; texto: string }[] = [
  { tecla: 'F2', accion: 'funcion', texto: 'Elegir función' },
  { tecla: 'F4', accion: 'asientos', texto: 'Ir al mapa de asientos' },
  { tecla: 'F7', accion: 'monto', texto: 'Monto recibido' },
  { tecla: 'F8', accion: 'cobrar', texto: 'Cobrar' },
  { tecla: 'F9', accion: 'buscar', texto: 'Buscar compra por código' },
]

export function accionDeTecla(e: Pick<KeyboardEvent, 'key' | 'altKey' | 'ctrlKey' | 'metaKey' | 'shiftKey'>): AccionAtajo | null {
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return null
  return ATAJOS.find((a) => a.tecla === e.key)?.accion ?? null
}

export const teclaDe = (accion: AccionAtajo) => ATAJOS.find((a) => a.accion === accion)?.tecla ?? ''

// --- mensajes propios de la taquilla ------------------------------------------------------------

/** Errores al apartar o crear la compra en taquilla. La plantilla de E12 §6 (duda 62). */
export function mensajeVenta(e: unknown, asientos: string[] = []): string {
  if (e instanceof ErrorApi) {
    switch (e.codigo) {
      case 'VENTA_CERRADA':
        return 'La venta en taquilla para esta función ya cerró. No se apartó ningún asiento ni se cobró nada. Elige otra función.'
      case 'TURNO_CAJA_REQUERIDO':
        return 'No tienes un turno de caja abierto. No se apartó ningún asiento. Abre un turno para vender.'
      case 'APARTADO_ACTIVO_EXISTENTE':
        return 'Este turno ya tiene asientos apartados para esta función. No se apartó ninguno nuevo. Cobra o cancela esa venta primero.'
      case 'DOCUMENTO_REQUERIDO':
        return 'Una boleta de este monto necesita el DNI del comprador. No se cobró nada. Escríbelo y vuelve a cobrar.'
      case 'ESTADO_INVALIDO':
        return 'Estos asientos ya tienen una compra en curso. No se cobró nada nuevo. Revisa la venta o cancélala.'
    }
  }
  return mensajeDeError(e, { asientos })
}

/** Errores del cierre (E07 §11, RN-46). */
export function mensajeCierre(e: unknown): string {
  if (e instanceof ErrorApi) {
    if (e.codigo === 'ESTADO_INVALIDO') {
      return 'Hay asientos apartados en este turno que todavía no se cobran. El turno sigue abierto. Cobra o cancela esa venta y vuelve a cerrar.'
    }
    if (e.codigo === 'VALIDACION') {
      return 'El efectivo contado no coincide con el esperado. El turno sigue abierto. Escribe el motivo de la diferencia para cerrarlo.'
    }
  }
  return mensajeDeError(e)
}

/** Errores al abrir un turno. */
export function mensajeApertura(e: unknown): string {
  if (e instanceof ErrorApi && e.codigo === 'ESTADO_INVALIDO') {
    return 'Ya tienes un turno abierto. No se abrió otro. Recarga la pantalla para seguir con él.'
  }
  return mensajeDeError(e)
}

// --- búsqueda, reembolsos y regularización -----------------------------------------------------

/** "kc-7h2k9qxm" o "7H2K 9QXM" → "KC-7H2K9QXM". `null` si no tiene la forma de un código. */
export function normalizarCodigoCompra(texto: string): string | null {
  const limpio = texto.toUpperCase().replace(/[\s-]/g, '').replace(/^KC/, '')
  return /^[A-Z0-9]{8}$/.test(limpio) ? `KC-${limpio}` : null
}

/** Reembolsos en efectivo que el cajero puede pagar (E09 §8: `pendiente_en_taquilla`). */
export const reembolsosPorPagar = (c: Pick<Compra, 'reembolsos'>) =>
  c.reembolsos.filter((r) => r.estado === 'pendiente_en_taquilla')

/**
 * Entradas que admiten regularización (E07 §6, RN-17): vigentes, no cortesía y no adulto. El
 * servidor tiene la última palabra (`ESTADO_INVALIDO`, `VENTA_CERRADA`).
 */
export const regularizables = (c: Pick<Compra, 'entradas'>) =>
  c.entradas.filter((e) => e.estado === 'vigente' && !e.es_cortesia && e.tipo_entrada !== 'adulto')

/** La regularización responde una compra (201) o la entrada ya regularizada (200). */
export const esCompra = (x: Compra | Entrada): x is Compra => 'items' in x && 'codigo' in x

/** E12 §5 (1.1.1): "Código QR de la entrada, asiento F-12". */
export const nombreQr = (etiqueta: string) => `Código QR de la entrada, asiento ${etiqueta}`
