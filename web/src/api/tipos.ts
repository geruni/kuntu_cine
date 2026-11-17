// Formas de las respuestas (E07). openapi.json describe rutas, parametros y cuerpos de entrada,
// pero el servidor no declara modelos de respuesta (duda 61): estas formas se copian de E07.

/** Monto en soles como texto decimal, p. ej. "18.50" (E07 §1). Nunca se convierte a float. */
export type Soles = string

export interface Cuenta {
  id: string
  tipo: 'cliente' | 'personal'
  correo: string
  nombre: string
  rol: string
  sede_id: string | null
  tiene_passkey: boolean
  creado_en: string
}

export interface Sede {
  id: string
  codigo: string
  nombre: string
  ciudad: string
  direccion: string
}

export interface Pelicula {
  id: string
  titulo: string
  sinopsis: string
  duracion_min: number
  clasificacion: string
  generos: string[]
  poster_url: string | null
  estreno_en: string | null
}

/** Forma corta de la película dentro de la cartelera y de `funcion_resumen`. */
export type PeliculaCorta = Pick<Pelicula, 'id' | 'titulo' | 'clasificacion' | 'duracion_min' | 'poster_url'>

/** E07 §4.1 */
export interface FuncionResumen {
  id: string
  pelicula: PeliculaCorta
  sede: Pick<Sede, 'id' | 'codigo' | 'nombre'>
  sala: { id: string; numero: number; tipo: string }
  formato: string
  idioma: string
  inicia_en: string
  termina_en: string
  estado: string
  venta_web_abierta: boolean
  precio_desde: Soles | null
  disponibilidad: { libres: number; capacidad: number }
}

export interface Cartelera {
  fecha: string
  sede_id: string
  peliculas: { pelicula: PeliculaCorta; funciones: FuncionResumen[] }[]
}

export interface Ficha {
  pelicula: Pelicula
  funciones: FuncionResumen[]
  preventa: { id: string; inicia_en: string; estado: string } | null
}

export interface Lista<T> {
  items: T[]
}

/** Respuesta de POST /autenticacion/sesiones (E07 §3). */
export type ResultadoCodigo = Cuenta | { registro_pendiente: true; token_registro: string }

export interface DocumentoLegal {
  tipo: 'terminos' | 'privacidad' | 'politica_cancelacion'
  version: string
  contenido_md: string
  vigente_desde: string
}

export interface LlaveDeAcceso {
  id: string
  nombre: string
  creado_en: string
  ultimo_uso_en: string | null
}

/** Estado de un asiento en una función (E02 §6). */
export type EstadoAsientoFuncion = 'libre' | 'apartado' | 'vendido' | 'bloqueado'

/** E07 §4.2 */
export interface AsientoMapa {
  id: string
  etiqueta: string
  fila: string
  numero: number
  columna: number
  tipo: 'regular' | 'prime' | 'silla_ruedas' | 'acompanante'
  clase_precio: string
  pareja_asiento_id: string | null
  estado: EstadoAsientoFuncion
  version: number
}

export interface MiApartado {
  id: string
  vence_en: string
  asiento_ids: string[]
}

/** E07 §4.2. `precios`: clase de precio → tipo de entrada → monto. */
export interface MapaFuncion {
  funcion_id: string
  generado_en: string
  sala: { filas: string[]; columnas: number }
  precios: Record<string, Record<string, Soles>>
  asientos: AsientoMapa[]
  mi_apartado: MiApartado | null
}

/** E07 §4, `POST /funciones/{id}/sugerencias`. */
export type Sugerencia =
  | { asiento_ids: string[]; total_adulto: Soles; motivo: null }
  | { asiento_ids: []; motivo: 'SIN_BLOQUE' | 'PRESUPUESTO_INSUFICIENTE' }

/** E07 §6.1 */
export interface Apartado {
  id: string
  funcion_id: string
  estado: string
  creado_en: string
  vence_en: string
  asientos: {
    asiento_id: string
    etiqueta: string
    tipo: string
    precios_por_tipo: Record<string, Soles>
    tipos_permitidos: string[]
  }[]
}

/** Estado de la compra (E02 §6, E05 §2.3). */
export type EstadoCompra = 'iniciada' | 'cobrada' | 'completada' | 'fallida' | 'expirada' | 'reembolsando' | 'reembolsada'

/** E07 §6.2 `pago`: el último intento. */
export interface PagoDeCompra {
  intento_pago_id: string
  medio: 'yape' | 'tarjeta' | 'efectivo'
  estado: 'en_proceso' | 'aprobado' | 'rechazado'
  motivo_rechazo: string | null
  reintentable: boolean | null
}

/** E07 §7 */
export interface Entrada {
  id: string
  estado: string
  compra_id: string
  codigo_compra: string | null
  funcion: FuncionResumen | { id: string }
  asiento_etiqueta: string
  tipo_entrada: string
  es_cortesia: boolean
  precio: Soles
  requiere_documento: boolean
  documento_texto: string | null
  /** Solo con `estado = "vigente"`. Nunca se registra en consola. */
  token_qr: string | null
  revendible: boolean
  oferta_reventa_id: string | null
  emitida_en: string
}

/** E07 §6.2 */
export interface Compra {
  id: string
  codigo: string
  canal: string
  origen: string
  estado: EstadoCompra
  funcion: FuncionResumen | { id: string }
  total: Soles
  vence_en: string
  items: { asiento_id: string; etiqueta: string | null; tipo_entrada: string; precio: Soles }[]
  comprobante_solicitado: { tipo: 'boleta' | 'factura' }
  pago: PagoDeCompra | null
  intentos_restantes: number
  entradas: Entrada[]
  reembolsos: { id: string; motivo: string; monto: Soles; medio: string; estado: string; creado_en: string; completado_en: string | null }[]
  comprobantes: { id: string; tipo: string; serie: string | null; numero: number | null; estado: string; total: Soles }[]
  motivo_fin: string | null
}

/** E07 §9 `oferta` de reventa. `comision` y `neto` los calcula el servidor (RN-32). */
export interface OfertaReventa {
  id: string
  entrada_id: string
  funcion: FuncionResumen | { id: string }
  asiento_etiqueta: string
  precio: Soles
  comision: Soles
  neto: Soles
  estado: 'publicada' | 'vendida' | 'retirada' | 'expirada'
  publicada_en: string
  cerrada_en: string | null
}

/** `opcion_cancelacion` (E07 §6, E02 §5): reembolso o cambio tras una función cancelada (RN-29). */
export interface OpcionCancelacion {
  id: string
  compra_id: string
  codigo_compra: string | null
  funcion_id: string
  funcion: FuncionResumen | null
  funcion_sugerida_id: string | null
  funcion_sugerida: FuncionResumen | null
  estado: 'pendiente' | 'reembolso_elegido' | 'cambio_elegido' | 'reembolso_automatico'
  monto: Soles
  /** Ids de las entradas anuladas por la cancelación. */
  entradas: string[]
  funcion_destino_id: string | null
  vence_en: string
  resuelta_en: string | null
}

/** E07 §11 `turno` (caja), con el arqueo parcial mientras está abierto. */
export interface Turno {
  id: string
  estado: 'abierto' | 'cerrado'
  sede_id: string
  abierto_en: string
  cerrado_en: string | null
  fondo_inicial: Soles
  ventas: { efectivo: Soles; yape: Soles; tarjeta: Soles }
  reembolsos_efectivo: Soles
  efectivo_esperado: Soles
  efectivo_contado: Soles | null
  diferencia: Soles | null
  motivo_diferencia: string | null
}

/** E07 §4.1 `funcion_detalle`: lo que la web usa de él (el ámbito de la fila, E09 §6.1). */
export type FuncionDetalle = FuncionResumen & {
  ambito_fila: string
  limites: { max_asientos_por_compra: number; max_asientos_por_cuenta: number | null }
}

/** E07 §5 `estado_fila`. */
export interface EstadoFila {
  ambito: string
  estado: 'programada' | 'abierta' | 'agotada' | 'cerrada'
  en_pausa: boolean
  abre_en: string | null
  admitidos_hasta: number
  ritmo_por_min: number
  sondeo_seg: number
  generado_en: string
}

/** E07 §5 `turno` de la fila (no confundir con `Turno`, el de caja). */
export interface TurnoFila {
  ambito: string
  estado_turno: 'antes_de_apertura' | 'en_espera' | 'admitido'
  ordinal: number | null
  pase_vence_en: string | null
  fila: EstadoFila
}

/** Respuesta del pago (E07 §6.3): la compra; en efectivo, con el vuelto que calculó el servidor. */
export type CompraPagada = Compra & { vuelto?: Soles }

/** E07 §6, `POST /taquilla/reembolsos/{id}/pago-en-efectivo`. */
export type Reembolso = Compra['reembolsos'][number]

/** E07 §8, `GET /sedes/{id}/aforo`. */
export interface AforoFuncion {
  funcion_id: string
  sala_numero: number
  pelicula_titulo: string
  inicia_en: string
  dentro: number
  capacidad: number
  porcentaje: number
  en_alerta: boolean
}

/** E07 §8, `GET /sedes/{id}/lectores`. */
export interface Lector {
  dispositivo_id: string
  nombre: string
  en_linea: boolean
  ultimo_latido_en: string | null
  ultima_sincronizacion_en: string | null
  pendientes_reportados: number
}

/** E07 §8, `POST /ingreso/dispositivos`. */
export interface Dispositivo {
  id: string
  sede_id: string
  nombre: string
}

/** E07 §8, `GET /ingreso/funciones`. */
export interface FuncionIngreso {
  id: string
  sala_numero: number
  pelicula_titulo: string
  clasificacion: string
  inicia_en: string
  ingreso_abre_en: string
  ingreso_cierra_en: string
}

export type EstadoEntrada = 'vigente' | 'usada' | 'anulada' | 'en_reventa' | 'vencida'

/** E07 §8.1. Sin datos personales. */
export interface Manifiesto {
  generado_en: string
  parametros: { ingreso_abre_min_antes: number; ingreso_cierra_min_despues: number }
  llaves: { kid: string; clave_publica: string }[]
  funciones: {
    id: string
    sede_codigo: string
    sala_numero: number
    pelicula_titulo: string
    clasificacion: string
    inicia_en: string
    termina_en: string
    entradas: {
      id: string
      asiento_etiqueta: string
      estado: EstadoEntrada
      tipo_entrada: string
      requiere_documento: boolean
      fuera: boolean
    }[]
  }[]
}

/** E07 §8.2 (y dudas 144 y 147: `inicia_en`; `entrada`, `verificar` y `aforo` pueden ser nulos). */
export interface ResultadoValidacion {
  id: string
  resultado: 'aceptada' | 'rechazada'
  motivo_rechazo: string | null
  entrada: { id: string; asiento_etiqueta: string; sala_numero: number; tipo_entrada: string; inicia_en?: string } | null
  verificar: { documento: boolean; documento_texto: string | null; edad_18: boolean } | null
  aforo: { dentro: number; capacidad: number } | null
}

/** E07 §8.3. */
export interface ResultadoSincronizacion {
  resultados: { id: string; estado: 'registrada' | 'ya_registrada'; conflicto: string | null }[]
}

/** Respuesta de cada operacion, por "METODO /ruta" (las mismas claves que acceso.ts). */
export interface Respuestas {
  'GET /api/v1/yo': Cuenta
  'POST /api/v1/autenticacion/codigos': Record<string, never>
  'POST /api/v1/autenticacion/sesiones': ResultadoCodigo
  'DELETE /api/v1/autenticacion/sesiones/actual': undefined
  'POST /api/v1/cuentas': Cuenta
  'GET /api/v1/documentos-legales/{tipo}': DocumentoLegal
  'GET /api/v1/sedes': Lista<Sede>
  'GET /api/v1/cartelera': Cartelera
  'GET /api/v1/peliculas': Lista<Pelicula>
  'GET /api/v1/peliculas/{pelicula_id}': Ficha
  'GET /api/v1/funciones': Lista<FuncionResumen> & { cursor_siguiente: string | null }
  // Opciones WebAuthn: se pasan tal cual a @simplewebauthn/browser.
  'POST /api/v1/autenticacion/passkeys/registro/opciones': Record<string, unknown>
  'POST /api/v1/autenticacion/passkeys/registro': { id: string; nombre: string }
  'POST /api/v1/autenticacion/passkeys/acceso/opciones': Record<string, unknown>
  'POST /api/v1/autenticacion/passkeys/acceso': Cuenta
  'GET /api/v1/yo/passkeys': Lista<LlaveDeAcceso>
  'DELETE /api/v1/yo/passkeys/{passkey_id}': undefined
  'GET /api/v1/funciones/{funcion_id}': FuncionDetalle
  'POST /api/v1/filas/{ambito}/turnos': TurnoFila
  'GET /api/v1/filas/{ambito}/turnos/mio': TurnoFila
  'DELETE /api/v1/filas/{ambito}/turnos/mio': undefined
  'GET /api/v1/filas/{ambito}/estado': EstadoFila
  'GET /api/v1/funciones/{funcion_id}/mapa': MapaFuncion
  'POST /api/v1/funciones/{funcion_id}/sugerencias': Sugerencia
  'POST /api/v1/apartados': Apartado
  'GET /api/v1/apartados/{apartado_id}': Apartado
  'DELETE /api/v1/apartados/{apartado_id}': undefined
  'POST /api/v1/compras': Compra
  'GET /api/v1/compras/{compra_id}': Compra
  // 200 o 202 (pago en proceso): en los dos casos, la compra (E07 §6.3).
  'POST /api/v1/compras/{compra_id}/pagos': CompraPagada
  'GET /api/v1/yo/compras': Lista<Compra> & { cursor_siguiente: string | null }
  'GET /api/v1/yo/entradas': Lista<Entrada>
  'GET /api/v1/entradas/{entrada_id}': Entrada
  'POST /api/v1/compras/{compra_id}/cancelacion': Compra
  'GET /api/v1/yo/opciones-cancelacion': Lista<OpcionCancelacion>
  'POST /api/v1/opciones-cancelacion/{opcion_id}/eleccion': OpcionCancelacion
  'POST /api/v1/reventas': OfertaReventa
  'DELETE /api/v1/reventas/{oferta_id}': OfertaReventa
  'GET /api/v1/yo/reventas': Lista<OfertaReventa>
  'GET /api/v1/funciones/{funcion_id}/reventas': Lista<OfertaReventa>
  // 201 compra de origen `reventa`; se paga como cualquier otra (E07 §6.3).
  'POST /api/v1/reventas/{oferta_id}/compras': Compra
  'POST /api/v1/autenticacion/personal/sesiones': { mfa: 'verificar' | 'enrolar' }
  'POST /api/v1/autenticacion/personal/totp/enrolamiento': { uri_otpauth: string; secreto: string }
  'POST /api/v1/autenticacion/personal/totp/verificacion': Cuenta
  'POST /api/v1/taquilla/turnos': Turno
  'GET /api/v1/taquilla/turnos/actual': Turno
  'POST /api/v1/taquilla/turnos/actual/cierre': Turno
  'GET /api/v1/taquilla/compras': Compra
  'POST /api/v1/taquilla/reembolsos/{reembolso_id}/pago-en-efectivo': Reembolso
  // 201 compra de regularización, o 200 entrada si la diferencia es 0 (E07 §6, E09 §17.3).
  'POST /api/v1/taquilla/entradas/{entrada_id}/regularizacion': Compra | Entrada
  'GET /api/v1/sedes/{sede_id}/aforo': Lista<AforoFuncion> & { conteo_completo: boolean }
  'GET /api/v1/sedes/{sede_id}/lectores': Lista<Lector> & { conteo_completo: boolean }
  'GET /api/v1/entradas/llaves-publicas': { llaves: { kid: string; algoritmo: string; clave_publica: string }[] }
  'POST /api/v1/ingreso/dispositivos': Dispositivo
  'GET /api/v1/ingreso/funciones': Lista<FuncionIngreso>
  'GET /api/v1/ingreso/manifiesto': Manifiesto
  'POST /api/v1/ingreso/validaciones': ResultadoValidacion
  'POST /api/v1/ingreso/sincronizaciones': ResultadoSincronizacion
  'POST /api/v1/ingreso/latidos': undefined
}
