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
  'GET /api/v1/funciones/{funcion_id}/mapa': MapaFuncion
  'POST /api/v1/funciones/{funcion_id}/sugerencias': Sugerencia
  'POST /api/v1/apartados': Apartado
  'GET /api/v1/apartados/{apartado_id}': Apartado
  'DELETE /api/v1/apartados/{apartado_id}': undefined
}
