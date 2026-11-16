// Mensajes de error por `codigo` (E12 §6). Nunca se muestra el `detalle` técnico.
// Plantilla: qué pasó · qué ocurre con tus asientos o tu dinero · qué puedes hacer.
import { ErrorApi, SinConexion } from '../api/cliente'
import { hora } from './formatos'
import { LlaveCancelada, MENSAJE_LLAVE_CANCELADA } from './llaves'

export interface Contexto {
  /** Asientos afectados, p. ej. ["F-12", "F-13"]. */
  asientos?: string[]
  /** Hasta cuándo sigue el apartado (instante ISO). */
  apartadoHasta?: string
  /** Motivo del rechazo del pago, ya en palabras ("fondos insuficientes"). */
  motivoPago?: string
  intentosRestantes?: number
  reintentable?: boolean
  maximo?: number
  yaTiene?: number
  /** `LIMITE_ASIENTOS` por compra (`max_asientos_por_compra`), no por cuenta en preventa. */
  porCompra?: boolean
}

export const MENSAJE_PAGO_EN_PROCESO =
  'Estamos confirmando tu pago. No cierres esta pantalla ni vuelvas a pagar. Si el pago se aprobó, recibirás tus entradas; si no podemos emitirlas, te devolveremos el dinero automáticamente.'

export const MENSAJE_SIN_CONEXION = "No hay conexión. Tus entradas siguen disponibles en 'Mis entradas'."

const lista = new Intl.ListFormat('es', { style: 'long', type: 'conjunction' })

function asientos(c: Contexto, uno: string, varios: string, ninguno: string): string {
  const a = c.asientos ?? []
  if (a.length === 0) return ninguno
  return a.length === 1 ? `${uno} ${a[0]}` : `${varios} ${lista.format(a)}`
}

/** Cierra la frase sin duplicar el punto de "p. m.". */
const frase = (texto: string) => (texto.endsWith('.') ? texto : `${texto}.`)

const hasta = (c: Contexto) => (c.apartadoHasta ? `hasta las ${hora(c.apartadoHasta)}` : 'unos minutos más')

type Plantilla = (c: Contexto, e: ErrorApi) => string

const MENSAJES: Record<string, Plantilla> = {
  ASIENTO_NO_DISPONIBLE: (c) =>
    `Alguien tomó ${asientos(c, 'el asiento', 'los asientos', 'los asientos que elegiste')} un instante antes. No se apartó ninguno. Elige otros.`,
  ASIENTO_AISLADO: (c) =>
    `Tu selección deja un asiento solo${c.asientos?.[0] ? ` (${c.asientos[0]})` : ''}. Mueve tu selección un lugar o incluye ese asiento.`,
  APARTADO_VENCIDO: () =>
    'Se acabó el tiempo y tus asientos quedaron libres. No se hizo ningún cobro. Puedes volver a elegir.',
  PAGO_RECHAZADO: (c) =>
    c.reintentable === false
      ? 'No pudimos procesar tu pago y la compra se canceló. No se hizo ningún cobro. Tus asientos quedaron libres.'
      : `Tu pago no pasó${c.motivoPago ? ` (${c.motivoPago})` : ''}. ${frase(`Tus asientos siguen apartados ${hasta(c)}`)}${
          c.intentosRestantes !== undefined
            ? ` Te ${c.intentosRestantes === 1 ? 'queda 1 intento' : `quedan ${c.intentosRestantes} intentos`}.`
            : ' Puedes intentarlo otra vez.'
        }`,
  PASARELA_NO_DISPONIBLE: (c) =>
    `El sistema de pagos no responde. ${frase(`Tus asientos siguen apartados ${hasta(c)}`)} Vuelve a intentar en unos segundos.`,
  PASE_REQUERIDO: () => 'Tu turno para comprar venció. Vuelve a la fila para recibir uno nuevo.',
  FILA_AGOTADA: () => 'Las entradas de esta preventa se agotaron. Gracias por esperar.',
  LIMITE_ASIENTOS: (c) =>
    c.porCompra && c.maximo !== undefined
      ? `Puedes elegir hasta ${c.maximo} asientos por compra. No se apartó ninguno. Quita alguno e inténtalo de nuevo.`
      : c.maximo !== undefined
      ? `Puedes comprar hasta ${c.maximo} entradas de esta película en preventa.${c.yaTiene !== undefined ? ` Ya tienes ${c.yaTiene}.` : ''}`
      : 'Superaste el número de entradas que puedes comprar para esta película en preventa.',
  LIMITE_DE_PETICIONES: () => 'Estás yendo muy rápido. Espera unos segundos e inténtalo de nuevo.',
  FUERA_DE_PLAZO: () =>
    'Solo se puede cancelar hasta 2 horas antes de la función. Aún puedes revender tu entrada.',
  CUENTA_BLOQUEADA: () => 'Demasiados intentos. Por seguridad, vuelve a intentar en 15 minutos.',
  ERROR_INTERNO: (_, e) =>
    `Algo falló de nuestro lado. No se hizo ningún cobro nuevo. Inténtalo otra vez; si persiste, indica el código ${e.trazaId ?? 'que aparece en tu pantalla'}.`,
  // Códigos que E12 §6 no redacta; se siguen su plantilla (duda 62).
  CODIGO_INVALIDO: () => 'El código no es correcto o ya venció. Revisa el último correo que te enviamos o pide otro código.',
  VALIDACION: () => 'Revisa los datos marcados e inténtalo de nuevo.',
  NO_AUTENTICADO: () => 'Tu sesión terminó. Ingresa de nuevo para continuar.',
  SIN_PERMISO: () => 'No tienes permiso para hacer esto con tu cuenta.',
  ASIENTO_RESTRINGIDO: () =>
    'Un asiento para acompañante solo se aparta junto con su espacio para silla de ruedas. No se apartó ninguno. Elige los dos o cambia tu selección.',
  APARTADO_ACTIVO_EXISTENTE: () =>
    'Ya tienes asientos apartados para esta función. No se apartó ninguno nuevo. Continúa con ellos o libéralos para elegir otros.',
  VENTA_CERRADA: () =>
    'La venta para esta función ya cerró. No se apartó ningún asiento ni se hizo ningún cobro. Elige otro horario.',
  TURNO_CAJA_REQUERIDO: () => 'No tienes un turno de caja abierto. No se apartó ni se cobró nada. Abre un turno para vender.',
  MFA_REQUERIDO: () => 'Falta tu segundo factor. Ingresa de nuevo con tu contraseña y el código de tu aplicación.',
  NO_ENCONTRADO: () => 'No encontramos lo que buscas. Puede que ya no esté disponible; vuelve a la cartelera.',
}

const GENERICO = 'No pudimos completar lo que pediste. No se hizo ningún cobro nuevo. Inténtalo otra vez.'

/** Mensaje para mostrar a la persona a partir de cualquier error. */
export function mensajeDeError(error: unknown, contexto: Contexto = {}): string {
  if (error instanceof SinConexion) return MENSAJE_SIN_CONEXION
  if (error instanceof LlaveCancelada) return MENSAJE_LLAVE_CANCELADA
  if (error instanceof ErrorApi) return (MENSAJES[error.codigo] ?? (() => GENERICO))(contexto, error)
  return GENERICO
}

/** Errores de campo de `VALIDACION` (`datos.errores[{campo, mensaje}]`, E07 §2), por campo. */
export function erroresDeCampo(error: unknown): Record<string, string> {
  if (!(error instanceof ErrorApi) || error.codigo !== 'VALIDACION') return {}
  const errores = error.datos.errores
  if (!Array.isArray(errores)) return {}
  const salida: Record<string, string> = {}
  for (const e of errores as { campo?: unknown }[]) {
    if (typeof e.campo === 'string') salida[e.campo] = 'Revisa este dato.'
  }
  return salida
}
