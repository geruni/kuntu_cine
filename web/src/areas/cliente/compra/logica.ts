// Lógica de los pasos 3 a 5 (E12 §2), sin React, para probarla con Vitest.
import { ErrorApi, SinConexion } from '../../../api/cliente'
import { DatosRechazados, PasarelaSinRespuesta, type DatosPago } from '../../../api/pasarela'
import type { Apartado, Compra } from '../../../api/tipos'
import { aCentimos } from '../../../componentes/formatos'

// --- tipos de entrada (paso 3) ---------------------------------------------------------------

/**
 * Nombre y documento de cada tipo de entrada. El apartado solo trae los códigos y sus precios
 * (E07 §6.1) y no hay una ruta pública de tipos: se copian de la semilla (E06, migración 0005).
 * Solo sirven para mostrar; el servidor decide el precio y si el tipo se permite (duda 125).
 */
const TIPOS: Record<string, { nombre: string; documento: string | null }> = {
  adulto: { nombre: 'Adulto', documento: null },
  nino: { nombre: 'Niño', documento: 'DNI o partida que acredite menos de 12 años' },
  adulto_mayor: { nombre: 'Adulto mayor', documento: 'DNI que acredite 60 años o más' },
  discapacidad: { nombre: 'Persona con discapacidad', documento: 'Carné del CONADIS' },
}

export const nombreTipo = (codigo: string) => TIPOS[codigo]?.nombre ?? codigo

/** Texto del documento que exige una tarifa reducida (RN-17), o null. */
export const documentoDe = (codigo: string) => TIPOS[codigo]?.documento ?? null

type AsientoApartado = Apartado['asientos'][number]

/** Adulto si se permite (la tarifa sin documento); si no, el primero (silla de ruedas). */
export function tipoInicial(asiento: AsientoApartado): string {
  return asiento.tipos_permitidos.includes('adulto') ? 'adulto' : (asiento.tipos_permitidos[0] ?? 'adulto')
}

export function eleccionInicial(apartado: Apartado, previa: Record<string, string> = {}): Record<string, string> {
  const salida: Record<string, string> = {}
  for (const a of apartado.asientos) {
    const p = previa[a.asiento_id]
    salida[a.asiento_id] = p && a.tipos_permitidos.includes(p) ? p : tipoInicial(a)
  }
  return salida
}

/** Total a mostrar, en céntimos, con los precios del apartado. Lo que se cobra lo calcula el servidor. */
export function totalCentimos(apartado: Apartado, eleccion: Record<string, string>): number {
  let total = 0
  for (const a of apartado.asientos) {
    const precio = a.precios_por_tipo[eleccion[a.asiento_id] ?? tipoInicial(a)]
    if (precio) total += aCentimos(precio)
  }
  return total
}

// --- comprobante (paso 3) ------------------------------------------------------------------

/** RN-25: una boleta de más de S/ 700 pide DNI (E12 §2). El servidor tiene la última palabra. */
export const MONTO_DNI_CENTIMOS = 70_000

export interface FormularioComprobante {
  tipo: 'boleta' | 'factura'
  dni: string
  ruc: string
  razonSocial: string
}

export const COMPROBANTE_INICIAL: FormularioComprobante = { tipo: 'boleta', dni: '', ruc: '', razonSocial: '' }

export const dniValido = (dni: string) => /^\d{8}$/.test(dni)

/** RUC de SUNAT: 11 dígitos, prefijo 10, 15, 17 o 20 y dígito verificador (módulo 11). */
export function rucValido(ruc: string): boolean {
  if (!/^(10|15|17|20)\d{9}$/.test(ruc)) return false
  const pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
  const suma = pesos.reduce((s, p, i) => s + p * Number(ruc[i]), 0)
  const resto = 11 - (suma % 11)
  const verificador = resto === 10 ? 0 : resto === 11 ? 1 : resto
  return verificador === Number(ruc[10])
}

/** Errores por campo (`dni`, `ruc`, `razon_social`), con el mensaje junto al campo (E12 §5). */
export function erroresComprobante(f: FormularioComprobante, pideDni: boolean): Record<string, string> {
  const e: Record<string, string> = {}
  if (f.tipo === 'boleta') {
    const dni = f.dni.trim()
    if (pideDni && !dni) e.dni = 'Para una boleta de más de S/ 700 necesitamos tu DNI.'
    else if (dni && !dniValido(dni)) e.dni = 'El DNI tiene 8 dígitos.'
  } else {
    if (!rucValido(f.ruc.trim())) e.ruc = 'Revisa el RUC: tiene 11 dígitos y empieza con 10, 15, 17 o 20.'
    if (!f.razonSocial.trim()) e.razon_social = 'Escribe la razón social tal como figura en SUNAT.'
  }
  return e
}

/** Cuerpo de `POST /compras` (E07 §6.2). Sin precios: los pone el servidor (RN-16). */
export function pedidoCompra(apartado: Apartado, eleccion: Record<string, string>, f: FormularioComprobante) {
  return {
    apartado_id: apartado.id,
    items: apartado.asientos.map((a) => ({ asiento_id: a.asiento_id, tipo_entrada: eleccion[a.asiento_id] ?? tipoInicial(a) })),
    comprobante:
      f.tipo === 'boleta'
        ? { tipo: 'boleta' as const, dni: f.dni.trim() || null }
        : { tipo: 'factura' as const, ruc: f.ruc.trim(), razon_social: f.razonSocial.trim() },
    correo_entrega: null,
  }
}

// --- lo que se guarda en sessionStorage --------------------------------------------------------

/** Lo mínimo de Storage que se usa; las pruebas pasan uno en memoria. */
export type Almacen = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

function leerJson<T>(almacen: Almacen, clave: string): T | null {
  try {
    const texto = almacen.getItem(clave)
    return texto ? (JSON.parse(texto) as T) : null
  } catch {
    return null
  }
}

function escribirJson(almacen: Almacen, clave: string, valor: unknown): void {
  try {
    almacen.setItem(clave, JSON.stringify(valor))
  } catch {
    // Almacenamiento lleno o bloqueado: la pantalla sigue, solo no sobrevive a una recarga.
  }
}

/** La compra en curso del paso 2 al 4: qué apartado y cómo corregir el reloj (E12 §2). */
export interface CompraEnCurso {
  apartadoId: string
  funcionId: string
  /** Hora del servidor − hora local, en ms (como en la pantalla de asientos). */
  desfaseMs: number
  titulo?: string
  peliculaId?: string
  compraId?: string
}

const CLAVE_EN_CURSO = 'kc-compra'
const CLAVE_ELECCION = 'kc-compra-eleccion'

export const leerEnCurso = (a: Almacen) => leerJson<CompraEnCurso>(a, CLAVE_EN_CURSO)
export const guardarEnCurso = (a: Almacen, c: CompraEnCurso) => escribirJson(a, CLAVE_EN_CURSO, c)

/** Lo elegido en el paso 3 se conserva si el apartado vence (E12 §5, criterio 2.2.1). */
export interface EleccionGuardada {
  apartadoId: string
  tipos: Record<string, string>
  comprobante: Omit<FormularioComprobante, 'dni'>
}

export const leerEleccion = (a: Almacen) => leerJson<EleccionGuardada>(a, CLAVE_ELECCION)
// El DNI no se guarda: es un dato sensible y se vuelve a pedir (E10).
export const guardarEleccion = (a: Almacen, e: EleccionGuardada) => escribirJson(a, CLAVE_ELECCION, e)

// --- clave de idempotencia del pago (paso 4) -----------------------------------------------

/**
 * El intento de pago de una compra, guardado en sessionStorage (E12 §2, paso 4). La clave se
 * genera al entrar a la pantalla y se reutiliza al reintentar o recargar; solo un rechazo trae
 * una nueva. El token va con ella: el servidor compara `medio` y `token` de una clave repetida
 * (`IDEMPOTENCIA_CONFLICTO`), así que un reintento tras un error de red debe mandar **lo mismo**.
 */
export interface PagoPendiente {
  clave: string
  medio?: DatosPago['medio']
  token?: string
  ultimos4?: string
}

const clavePago = (compraId: string) => `kc-pago:${compraId}`

export function pagoPendiente(a: Almacen, compraId: string, nuevaClave: () => string): PagoPendiente {
  const previo = leerJson<PagoPendiente>(a, clavePago(compraId))
  if (previo && typeof previo.clave === 'string' && previo.clave) return previo
  const nuevo = { clave: nuevaClave() }
  escribirJson(a, clavePago(compraId), nuevo)
  return nuevo
}

export function guardarToken(a: Almacen, compraId: string, p: PagoPendiente, medio: DatosPago['medio'], token: string, ultimos4?: string): PagoPendiente {
  const nuevo: PagoPendiente = { clave: p.clave, medio, token, ...(ultimos4 ? { ultimos4 } : {}) }
  escribirJson(a, clavePago(compraId), nuevo)
  return nuevo
}

/** Tras un rechazo: clave nueva y sin token (el anterior ya se usó en un cargo). */
export function renovarPago(a: Almacen, compraId: string, nuevaClave: () => string): PagoPendiente {
  const nuevo = { clave: nuevaClave() }
  escribirJson(a, clavePago(compraId), nuevo)
  return nuevo
}

export function olvidarPago(a: Almacen, compraId: string): void {
  try {
    a.removeItem(clavePago(compraId))
  } catch {
    // Nada que borrar.
  }
}

// --- datos del medio de pago ------------------------------------------------------------------

export interface FormularioPago {
  medio: 'yape' | 'tarjeta'
  celular: string
  codigo: string
  numero: string
  vencimiento: string
  cvv: string
  titular: string
}

export const PAGO_INICIAL: FormularioPago = { medio: 'yape', celular: '', codigo: '', numero: '', vencimiento: '', cvv: '', titular: '' }

const soloDigitos = (s: string) => s.replace(/\D/g, '')

export function luhn(numero: string): boolean {
  let suma = 0
  for (let i = 0; i < numero.length; i++) {
    let d = Number(numero[numero.length - 1 - i])
    if (i % 2 === 1) {
      d *= 2
      if (d > 9) d -= 9
    }
    suma += d
  }
  return numero.length > 0 && suma % 10 === 0
}

/** Orden en que se ven los campos del pago (Yape y luego tarjeta): con errores, el foco va al primero
 *  (E12 §5, 3.3.1). */
export const CAMPOS_PAGO = ['celular', 'codigo', 'numero', 'vencimiento', 'cvv', 'titular'] as const

/** Errores por campo antes de tokenizar. `ahora` decide si la tarjeta ya venció. */
export function erroresPago(f: FormularioPago, ahora: Date): Record<string, string> {
  const e: Record<string, string> = {}
  if (f.medio === 'yape') {
    if (!/^9\d{8}$/.test(soloDigitos(f.celular))) e.celular = 'El celular tiene 9 dígitos y empieza con 9.'
    if (!/^\d{6}$/.test(soloDigitos(f.codigo))) e.codigo = 'El código de aprobación de Yape tiene 6 dígitos.'
    return e
  }
  const numero = soloDigitos(f.numero)
  if (numero.length < 13 || numero.length > 19 || !luhn(numero)) e.numero = 'Revisa el número de la tarjeta.'
  const v = /^(\d{2})\s*\/\s*(\d{2})$/.exec(f.vencimiento.trim())
  const mes = v ? Number(v[1]) : 0
  if (!v || mes < 1 || mes > 12) e.vencimiento = 'Escribe el vencimiento como MM/AA.'
  else {
    const anio = 2000 + Number(v[2])
    const actual = ahora.getFullYear() * 12 + ahora.getMonth()
    if (anio * 12 + (mes - 1) < actual) e.vencimiento = 'Esta tarjeta ya venció.'
  }
  if (!/^\d{3,4}$/.test(f.cvv.trim())) e.cvv = 'El código de seguridad tiene 3 o 4 dígitos.'
  if (!f.titular.trim()) e.titular = 'Escribe el nombre como aparece en la tarjeta.'
  return e
}

/** Lo que se manda a la pasarela para tokenizar (E08 §5.1). */
export function datosParaTokenizar(f: FormularioPago): DatosPago {
  if (f.medio === 'yape') return { medio: 'yape', celular: soloDigitos(f.celular), codigo: soloDigitos(f.codigo) }
  const v = /^(\d{2})\s*\/\s*(\d{2})$/.exec(f.vencimiento.trim())
  return {
    medio: 'tarjeta',
    numero: soloDigitos(f.numero),
    vencimiento: v ? `${v[1]}/${v[2]}` : f.vencimiento.trim(),
    cvv: f.cvv.trim(),
    titular: f.titular.trim().toUpperCase(),
  }
}

// --- qué hacer con la respuesta del pago -----------------------------------------------------

const MOTIVOS: Record<string, string> = {
  fondos_insuficientes: 'fondos insuficientes',
  sospecha_fraude: 'el banco no autorizó la operación',
  codigo_invalido: 'el código de aprobación no es válido',
  cuenta_bloqueada: 'la cuenta de Yape está bloqueada',
  tarjeta_vencida: 'la tarjeta está vencida',
  sin_cargo: 'no recibimos confirmación del pago',
}

export const motivoEnPalabras = (motivo: string | null | undefined) =>
  motivo ? (MOTIVOS[motivo] ?? motivo.replace(/_/g, ' ')) : undefined

export type Desenlace =
  /** Rechazo que permite otro intento: clave nueva y el mensaje con los intentos. */
  | { tipo: 'rechazo'; reintentable: true; motivo?: string; intentosRestantes?: number }
  /** Rechazo definitivo: la compra ya no se puede pagar. */
  | { tipo: 'rechazo'; reintentable: false; motivo?: string }
  /** No se sabe si el pago llegó o no se envió: se reintenta con la MISMA clave y el mismo token. */
  | { tipo: 'misma_clave'; error: unknown }
  /** Dos peticiones con la misma clave se cruzaron: reintentar en 1 s con la misma (E07 §6.3). */
  | { tipo: 'en_curso' }
  | { tipo: 'vencido' }
  /** La pasarela no aceptó los datos al tokenizar: corregirlos (aún no se cobró nada). */
  | { tipo: 'datos' }
  /** La compra cambió por otro lado (otra pestaña, el aviso): mirar su estado. */
  | { tipo: 'ver_compra' }
  | { tipo: 'otro'; error: unknown }

export function desenlaceDeError(e: unknown): Desenlace {
  if (e instanceof DatosRechazados) return { tipo: 'datos' }
  if (e instanceof PasarelaSinRespuesta || e instanceof SinConexion) return { tipo: 'misma_clave', error: e }
  if (!(e instanceof ErrorApi)) return { tipo: 'misma_clave', error: e }
  switch (e.codigo) {
    case 'PAGO_RECHAZADO': {
      const d = e.datos
      const motivo = motivoEnPalabras(typeof d.motivo === 'string' ? d.motivo : null)
      const restantes = typeof d.intentos_restantes === 'number' ? d.intentos_restantes : undefined
      const definitivo = d.reintentable === false || d.compra_estado === 'fallida' || restantes === 0
      return definitivo
        ? { tipo: 'rechazo', reintentable: false, motivo }
        : { tipo: 'rechazo', reintentable: true, motivo, intentosRestantes: restantes }
    }
    case 'IDEMPOTENCIA_EN_CURSO':
      return { tipo: 'en_curso' }
    case 'APARTADO_VENCIDO':
      return { tipo: 'vencido' }
    case 'ESTADO_INVALIDO':
    case 'IDEMPOTENCIA_CONFLICTO':
      return { tipo: 'ver_compra' }
    case 'PASARELA_NO_DISPONIBLE':
    case 'ERROR_INTERNO':
      // No se envió nada, o no se sabe: repetir lo mismo nunca cobra dos veces.
      return { tipo: 'misma_clave', error: e }
    default:
      return e.estado >= 500 ? { tipo: 'misma_clave', error: e } : { tipo: 'otro', error: e }
  }
}

// --- estado de la compra (paso 5) ----------------------------------------------------------

export type VistaCompra =
  | 'por_pagar'
  /** 202 o pago en proceso: "Estamos confirmando tu pago". Nunca se muestra como rechazado. */
  | 'confirmando'
  | 'completada'
  | 'reembolsando'
  | 'reembolsada'
  | 'fallida'
  | 'expirada'

export function vistaCompra(c: Pick<Compra, 'estado' | 'pago'>): VistaCompra {
  switch (c.estado) {
    case 'iniciada':
      return c.pago?.estado === 'en_proceso' ? 'confirmando' : 'por_pagar'
    // Cobrada: el pago se aprobó y las entradas se están emitiendo.
    case 'cobrada':
      return 'confirmando'
    default:
      return c.estado
  }
}

/** Estados en los que la compra ya no cambia por sí sola (no hace falta seguir escuchando). */
export const esFinal = (v: VistaCompra) => v !== 'confirmando'

/** Cada compra que se muestra en el historial, en palabras. */
export const ESTADO_EN_PALABRAS: Record<VistaCompra, string> = {
  por_pagar: 'Pendiente de pago',
  confirmando: 'Confirmando el pago',
  completada: 'Completada',
  reembolsando: 'Devolución en curso',
  reembolsada: 'Devuelta',
  fallida: 'No se completó',
  expirada: 'Venció sin pagar',
}
