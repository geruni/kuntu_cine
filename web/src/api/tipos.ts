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
  /**
   * Permisos de E02 §5 que da el rol (T-051; vacío para clientes). Solo sirve para mostrar u
   * ocultar pantallas y botones: el servidor vuelve a comprobar cada ruta.
   */
  permisos: string[]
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
// --- Gestión (T-045; E07 §5, §12 a §14). Las formas que E07 no fija son las de las vistas del
// servidor (dudas 70 y 79 de la verificadora): las columnas de E06 con sus nombres. ---------------

/** `GET /admin/tipos-entrada` (E07 §13; E06 §4). */
export interface TipoEntradaAdmin {
  codigo: string
  abreviatura: string
  nombre: string
  descuento_pct: string
  requiere_documento: boolean
  documento_texto: string | null
  revendible: boolean
  activo: boolean
}

export interface VersionResumen {
  id: string
  numero: number
  estado: 'borrador' | 'pendiente_aprobacion' | 'aprobada' | 'rechazada'
  nota: string
  tope_descuento_pct: string
  vigente_desde: string | null
  vigente_hasta: string | null
  basada_en_id: string | null
  creado_en: string
}

export interface PrecioBase {
  sede_id: string
  formato: '2D' | '3D'
  clase_precio: 'regular' | 'prime'
  monto: Soles
  piso: Soles
  techo: Soles
}

/** E09 §2.2. Las ocupaciones llegan como número (`0.4`); se envían como texto. */
export interface CondicionesRegla {
  dias_semana: number[] | null
  hora_desde: string | null
  hora_hasta: string | null
  ocupacion_actual_min: number | string | null
  ocupacion_actual_max: number | string | null
  ocupacion_esperada_min: number | string | null
  ocupacion_esperada_max: number | string | null
  sede_ids: string[] | null
  formatos: string[] | null
  clases_precio: string[] | null
}

export interface ReglaPrecio {
  /** Sin id: regla nueva (el servidor le da uno). */
  id?: string
  nombre: string
  prioridad: number
  ajuste_pct: string
  activa: boolean
  condiciones: Partial<CondicionesRegla>
}

/** E07 §13.1 */
export interface VersionPrecios extends VersionResumen {
  precios_base: PrecioBase[]
  reglas: ReglaPrecio[]
}

/** E07 §13.2 */
export interface SimulacionPrecios {
  semana_inicio: string
  funciones_evaluadas: number
  resumen: {
    precio_adulto_promedio_actual: Soles | null
    precio_adulto_promedio_nuevo: Soles | null
    ingreso_esperado_actual: Soles
    ingreso_esperado_nuevo: Soles
  }
  errores: { funcion_id: string; clase_precio: string; tipo_entrada: string | null; motivo: string }[]
  requiere_aprobacion: boolean
  cambios_grandes: { tipo: string; nombre?: string; cambio_pct: string; [clave: string]: unknown }[]
  detalle: {
    funcion_id: string
    clase_precio: string
    precio_adulto_actual: Soles | null
    precio_adulto_nuevo: Soles | null
    reglas_aplicadas: string[]
    tope_aplicado: boolean
    limite_aplicado: 'piso' | 'techo' | null
  }[]
}

/** `202 REQUIERE_APROBACION` (E07 §13, §14): no es un error. */
export interface RequiereAprobacion {
  codigo: 'REQUIERE_APROBACION'
  solicitud_aprobacion_id: string
  cortesia_id?: string
}

/** `GET /admin/parametros` (E06 §2). */
export interface ParametroAdmin {
  clave: string
  valor: unknown
  minimo: number | null
  maximo: number | null
  descripcion: string
}

/** `GET /admin/aprobaciones` (E07 §13). `resumen` lo arma el módulo que pidió la aprobación. */
export interface SolicitudAprobacion {
  id: string
  tipo: 'cambio_precio' | 'cortesia_masiva' | string
  referencia_id: string
  solicitante: { id: string }
  resumen: Record<string, unknown>
  estado: 'pendiente' | 'aprobada' | 'rechazada' | 'cancelada'
  aprobador: { id: string } | null
  comentario: string | null
  creado_en: string
  resuelta_en: string | null
}

/** E07 §5 (columnas de E06 §6). */
export interface PreventaAdmin {
  id: string
  pelicula_id: string
  nombre: string
  inicia_en: string
  ritmo_admision_por_min: number
  max_activos: number | null
  max_asientos_por_compra: number
  max_asientos_por_cuenta: number
  estado: 'programada' | 'abierta' | 'agotada' | 'cerrada'
  ambito: string
  funcion_ids: string[]
  creado_en: string
  cerrada_en: string | null
}

export interface SedeAdmin extends Sede {
  zona_precio: string
  activa: boolean
}

export interface SalaAdmin {
  id: string
  sede_id: string
  numero: number
  tipo: 'regular' | '3d' | 'prime'
  capacidad: number
  activa: boolean
}

export interface PeliculaAdmin extends Pelicula {
  popularidad_estimada: string
  activa: boolean
}

/** `GET /admin/funciones` (E07 §12). */
export interface FuncionAdmin {
  id: string
  pelicula_id: string
  titulo: string
  sede_id: string
  sala_id: string
  sala_numero: number
  formato: '2D' | '3D'
  idioma: string
  inicia_en: string
  termina_en: string
  ocupa_sala_hasta: string
  venta_desde: string
  estado: string
  capacidad: number
  reprogramada_desde_id: string | null
}

export interface CancelacionFuncion {
  funcion_id: string
  estado: 'cancelada'
  compras_afectadas: number
}

export interface CambioBloqueo {
  funcion_id: string
  asientos: { asiento_id: string; estado: string; version: number }[]
}

/** E07 §14 (columnas de E06 §9, con `items` y `entradas`). */
export interface Cortesia {
  id: string
  estado: 'pendiente_aprobacion' | 'emitida' | 'rechazada'
  motivo: string
  cantidad: number
  destinatario_correo: string | null
  solicitante_id: string
  creado_en: string
  emitida_en: string | null
  items: { funcion_id: string; asiento_ids: string[] }[]
  entradas: Entrada[]
}

// --- T-051: cuenta, notificaciones y reclamos (E07 §3, §10) -------------------------------

export interface SesionAbierta {
  id: string
  dispositivo: string | null
  creado_en: string
  ultimo_uso_en: string
  actual: boolean
}

export interface Consentimientos {
  terminos: { version: string; registrado_en: string } | null
  privacidad: { version: string; registrado_en: string } | null
  marketing: { otorgado: boolean; registrado_en: string | null }
}

export interface Notificacion {
  id: string
  tipo: string
  titulo: string
  cuerpo: string
  datos: Record<string, unknown>
  leida_en: string | null
  creado_en: string
}

export interface Bandeja {
  items: Notificacion[]
  no_leidas: number
  cursor_siguiente: string | null
}

export type EstadoReclamo = 'registrado' | 'en_atencion' | 'respondido'

/** `201` de `POST /reclamos`: el código de seguimiento solo llega aquí (duda 321). */
export interface ConstanciaReclamo {
  numero: string
  codigo_seguimiento: string
  vence_en: string
}

export interface SeguimientoReclamo {
  numero: string
  tipo: 'reclamo' | 'queja'
  estado: EstadoReclamo
  registrado_en: string
  vence_en: string
  respuesta: string | null
  respondido_en: string | null
}

/** `reclamo_completo` (duda 322): la hoja entera, para quien la atiende. */
export interface ReclamoCompleto extends SeguimientoReclamo {
  id: string
  sede_id: string
  cuenta_id: string | null
  nombre: string
  doc_tipo: string
  doc_numero: string
  domicilio: string
  telefono: string | null
  correo: string
  es_menor: boolean
  apoderado_nombre: string | null
  bien_tipo: 'producto' | 'servicio'
  monto_reclamado: Soles | null
  descripcion: string
  pedido: string
  compra_id: string | null
  codigo_compra: string | null
  respondido_por: string | null
}

// --- T-051: finanzas, auditoría, personal, antifraude, pronóstico y panel (E07 §3, §14) -----

/** Duda 306. */
export interface Diferencia {
  id: string
  tipo: string
  pasarela: string
  referencia_pasarela: string | null
  compra_id: string | null
  monto_pasarela: Soles | null
  monto_sistema: Soles | null
  estado: 'abierta' | 'resuelta'
  detectada_en: string
  resuelta_por: string | null
  resolucion: string | null
  resuelta_en: string | null
}

export interface EjecucionConciliacion {
  fecha: string
  cargos: number
  reembolsos: number
  diferencias_nuevas: number
}

/** Duda 305: `compra.reembolsos` más lo que finanzas necesita. */
export interface ReembolsoFinanzas {
  id: string
  motivo: string
  monto: Soles
  medio: string
  estado: string
  creado_en: string
  completado_en: string | null
  compra_id: string | null
  motivo_texto: string | null
  solicitado_por: string | null
  intentos: number
}

export interface RegistroAuditoria {
  seq: number
  ocurrido_en: string
  actor_id: string | null
  actor_rol: string | null
  accion: string
  entidad: string
  entidad_id: string | null
  datos: Record<string, unknown>
  hash: string
}

export type VerificacionAuditoria =
  | { integra: true; registros: number; ultimo_hash: string | null }
  | { integra: false; primer_seq_alterado: number }

export interface PersonalAdmin {
  id: string
  correo: string
  nombre: string
  rol: string
  sede_id: string | null
  activo: boolean
  mfa_enrolado: boolean
  debe_cambiar_contrasena: boolean
  creado_en: string
  ultimo_acceso_en: string | null
}

export interface AlertaAntifraude {
  id: string
  regla: string
  cuenta_id: string | null
  compra_id: string | null
  detalle: Record<string, unknown>
  estado: 'abierta' | 'revisada'
  creado_en: string
}

/** Duda 337: métricas como fracciones (números JSON de 4 decimales). */
export interface MetricasCorrida {
  unidad?: string
  mape_modelo?: number
  mape_linea_base?: number
  wape_modelo?: number
  wape_linea_base?: number
  dulceria_wape_modelo?: number
  dulceria_wape_linea_base?: number
  funciones_pronosticadas?: number
  error?: string
}

export interface CorridaPronostico {
  id: string
  semana_inicio: string
  ejecutada_en: string
  estado: 'pendiente' | 'completada' | 'fallida'
  modelo: string | null
  supera_linea_base: boolean | null
  metricas?: MetricasCorrida | null
}

/** Duda 340: cantidades como texto ("35.3", "0.235"). */
export interface PronosticoFunciones {
  corrida: CorridaPronostico | null
  items: {
    funcion_id: string
    sede_id: string
    pelicula_titulo: string
    inicia_en: string
    capacidad: number
    entradas_esperadas: string
    ocupacion_esperada: string
  }[]
}

export interface PronosticoDulceria {
  corrida: CorridaPronostico | null
  items: { sede_id: string; fecha: string; producto: string; unidades_esperadas: string }[]
}

/** Dudas 346 a 349. */
export interface Panel {
  ventas_por_dia: { fecha: string; compras: number; entradas: number; total: Soles }[]
  ocupacion_por_sede: {
    sede_id: string
    sede_codigo: string
    funciones: number
    capacidad: number
    vendidas: number
    ocupacion: string
  }[]
  por_medio_de_pago: { medio: string; compras: number; total: Soles }[]
  por_tipo_entrada: { tipo_entrada: string; entradas: number; total: Soles }[]
  pronostico_vs_real: {
    corridas: CorridaPronostico[]
    items: {
      funcion_id: string
      sede_id: string
      sede_codigo: string
      pelicula_titulo: string
      inicia_en: string
      capacidad: number
      corrida_id: string
      supera_linea_base: boolean | null
      entradas_esperadas: string
      entradas_vendidas: number
      diferencia: string
    }[]
  }
}

type Paginada<T> = Lista<T> & { cursor_siguiente: string | null }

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
  // Gestión (T-045)
  'GET /api/v1/admin/tipos-entrada': Lista<TipoEntradaAdmin>
  'POST /api/v1/admin/tipos-entrada': TipoEntradaAdmin
  'PUT /api/v1/admin/tipos-entrada/{codigo}': TipoEntradaAdmin
  'GET /api/v1/admin/versiones-precios': Lista<VersionResumen> & { vigente_id: string | null }
  'POST /api/v1/admin/versiones-precios': VersionPrecios
  'GET /api/v1/admin/versiones-precios/{version_id}': VersionPrecios
  'PUT /api/v1/admin/versiones-precios/{version_id}': VersionPrecios
  'POST /api/v1/admin/versiones-precios/{version_id}/simulacion': SimulacionPrecios
  // 200 versión `aprobada` o 202 REQUIERE_APROBACION (E09 §2.6).
  'POST /api/v1/admin/versiones-precios/{version_id}/publicacion': VersionPrecios | RequiereAprobacion
  'GET /api/v1/admin/parametros': Lista<ParametroAdmin>
  'PUT /api/v1/admin/parametros/{clave}': ParametroAdmin
  'GET /api/v1/admin/aprobaciones': Lista<SolicitudAprobacion>
  'POST /api/v1/admin/aprobaciones/{solicitud_id}/aprobacion': SolicitudAprobacion
  'POST /api/v1/admin/aprobaciones/{solicitud_id}/rechazo': SolicitudAprobacion
  'GET /api/v1/admin/preventas': Lista<PreventaAdmin>
  'POST /api/v1/admin/preventas': PreventaAdmin
  'PATCH /api/v1/admin/preventas/{preventa_id}': PreventaAdmin
  'PUT /api/v1/admin/preventas/{preventa_id}/ritmo': PreventaAdmin
  'POST /api/v1/admin/preventas/{preventa_id}/cierre': PreventaAdmin
  'GET /api/v1/admin/sedes': Lista<SedeAdmin>
  'GET /api/v1/admin/peliculas': Lista<PeliculaAdmin>
  'POST /api/v1/admin/peliculas': PeliculaAdmin
  'PATCH /api/v1/admin/peliculas/{pelicula_id}': PeliculaAdmin
  'GET /api/v1/admin/salas': Lista<SalaAdmin>
  'POST /api/v1/admin/salas': SalaAdmin
  'PATCH /api/v1/admin/salas/{sala_id}': SalaAdmin
  'GET /api/v1/admin/funciones': Lista<FuncionAdmin>
  'POST /api/v1/admin/funciones': FuncionAdmin
  'PATCH /api/v1/admin/funciones/{funcion_id}': FuncionAdmin
  'POST /api/v1/admin/funciones/{funcion_id}/cancelacion': CancelacionFuncion
  'POST /api/v1/admin/funciones/{funcion_id}/reprogramacion': FuncionAdmin
  'POST /api/v1/admin/funciones/{funcion_id}/bloqueos': CambioBloqueo
  'DELETE /api/v1/admin/funciones/{funcion_id}/bloqueos': CambioBloqueo
  // 201 cortesía `emitida` o 202 REQUIERE_APROBACION con `cortesia_id` (E07 §14).
  'POST /api/v1/admin/cortesias': Cortesia | RequiereAprobacion
  'GET /api/v1/admin/cortesias': Lista<Cortesia>
  // T-051
  'GET /api/v1/yo/sesiones': Lista<SesionAbierta>
  'DELETE /api/v1/yo/sesiones/{sesion_id}': undefined
  'GET /api/v1/yo/consentimientos': Consentimientos
  'PUT /api/v1/yo/consentimientos/marketing': Consentimientos
  'GET /api/v1/yo/datos': Record<string, unknown>
  'DELETE /api/v1/yo': undefined
  'GET /api/v1/yo/notificaciones': Bandeja
  'POST /api/v1/yo/notificaciones/{notificacion_id}/lectura': undefined
  'POST /api/v1/reclamos': ConstanciaReclamo
  'GET /api/v1/reclamos/{numero}': SeguimientoReclamo
  'GET /api/v1/admin/reclamos': Lista<ReclamoCompleto>
  'POST /api/v1/admin/reclamos/{reclamo_id}/atencion': ReclamoCompleto
  'POST /api/v1/admin/reclamos/{reclamo_id}/respuesta': ReclamoCompleto
  'GET /api/v1/admin/conciliacion/diferencias': Lista<Diferencia>
  'POST /api/v1/admin/conciliacion/ejecuciones': EjecucionConciliacion
  'POST /api/v1/admin/conciliacion/diferencias/{diferencia_id}/resolucion': Diferencia
  'GET /api/v1/admin/reembolsos': Lista<ReembolsoFinanzas>
  'POST /api/v1/admin/reembolsos-manuales': ReembolsoFinanzas
  'GET /api/v1/admin/auditoria': Paginada<RegistroAuditoria>
  'GET /api/v1/admin/auditoria/verificacion': VerificacionAuditoria
  'GET /api/v1/admin/personal': Paginada<PersonalAdmin>
  'POST /api/v1/admin/personal': PersonalAdmin
  'PATCH /api/v1/admin/personal/{cuenta_id}': PersonalAdmin
  'POST /api/v1/admin/personal/{cuenta_id}/restablecimiento-mfa': undefined
  'GET /api/v1/admin/alertas-antifraude': Paginada<AlertaAntifraude>
  'POST /api/v1/admin/alertas-antifraude/{alerta_id}/revision': AlertaAntifraude
  'GET /api/v1/admin/pronosticos/corridas': Lista<CorridaPronostico>
  'POST /api/v1/admin/pronosticos/corridas': { corrida: CorridaPronostico }
  'GET /api/v1/admin/pronosticos/funciones': PronosticoFunciones
  'GET /api/v1/admin/pronosticos/dulceria': PronosticoDulceria
  'GET /api/v1/admin/panel': Panel
}
