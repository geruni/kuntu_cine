// Cliente de eventos en vivo con el protocolo de E08 §3.3. El canal es de mejor esfuerzo: la
// verdad la da la instantánea HTTP; los mensajes solo la adelantan.

export type TipoEvento =
  | 'resincronizar'
  | 'asientos.cambiados'
  | 'funcion.agotada'
  | 'funcion.cancelada'
  | 'compra.actualizada'
  | 'notificacion.nueva'
  | 'aforo.actualizado'
  | 'aforo.alerta'
  | 'fin'

const TIPOS: TipoEvento[] = [
  'resincronizar',
  'asientos.cambiados',
  'funcion.agotada',
  'funcion.cancelada',
  'compra.actualizada',
  'notificacion.nueva',
  'aforo.actualizado',
  'aforo.alerta',
  'fin',
]

export interface MensajeVivo {
  tipo: TipoEvento
  canal: string
  datos: Record<string, unknown>
}

/** Lo mínimo de EventSource que se usa; las pruebas lo reemplazan. */
export interface FuenteEventos {
  addEventListener(tipo: string, fn: (e: MessageEvent<string>) => void): void
  onerror: ((e: Event) => void) | null
  onopen: ((e: Event) => void) | null
  close(): void
}

export interface OpcionesVivo {
  canales: string[]
  /** Pide la instantánea HTTP del canal y la aplica (E08 §3.3 regla 1). */
  instantanea: (canal: string) => Promise<void>
  /** Aplica un mensaje que llegó con la instantánea ya aplicada. */
  alMensaje: (m: MensajeVivo) => void
  /** `fin` con `pase_vencido` o `sesion_cerrada`: no se reconecta (regla 6). */
  alFin?: (motivo: string, canal: string) => void
  crearFuente?: (url: string) => FuenteEventos
  azar?: () => number
  ahoraVisible?: () => boolean
  /** Red de seguridad: instantánea de los canales `funcion` cada 30 s si la pantalla se ve (regla 5). */
  sondeoMs?: number
}

const MAX_ESPERA_MS = 15_000
const REINTENTO_INSTANTANEA_MS = 2_000

/** Espera antes del intento `n` (0, 1, 2…): 1, 2, 4… s hasta 15 s, con aleatoriedad (regla 4). */
export function esperaReconexion(n: number, azar: () => number = Math.random): number {
  const base = Math.min(MAX_ESPERA_MS, 1000 * 2 ** n)
  return Math.round(base / 2 + (azar() * base) / 2)
}

export function urlEventos(canales: string[]): string {
  const p = new URLSearchParams()
  for (const c of canales) p.append('canal', c)
  return `/api/v1/eventos?${p.toString()}`
}

export class CanalesEnVivo {
  private fuente: FuenteEventos | null = null
  private intentos = 0
  private cerrado = false
  private reconexion: ReturnType<typeof setTimeout> | null = null
  private sondeo: ReturnType<typeof setInterval> | null = null
  /** Canales esperando su instantánea, con los mensajes que llegaron mientras tanto (regla 2). */
  private readonly pendientes = new Map<string, MensajeVivo[]>()
  private readonly op: Required<Omit<OpcionesVivo, 'alFin'>> & Pick<OpcionesVivo, 'alFin'>

  constructor(opciones: OpcionesVivo) {
    this.op = {
      crearFuente: (url) => new EventSource(url, { withCredentials: true }) as unknown as FuenteEventos,
      azar: Math.random,
      ahoraVisible: () => typeof document === 'undefined' || document.visibilityState === 'visible',
      sondeoMs: 30_000,
      ...opciones,
    }
  }

  abrir(): void {
    this.cerrado = false
    this.conectar()
    const funciones = this.op.canales.filter((c) => c.startsWith('funcion:'))
    if (funciones.length > 0 && this.op.sondeoMs > 0) {
      this.sondeo = setInterval(() => {
        if (this.op.ahoraVisible()) for (const c of funciones) this.resincronizar(c)
      }, this.op.sondeoMs)
    }
  }

  cerrar(): void {
    this.cerrado = true
    this.fuente?.close()
    this.fuente = null
    if (this.reconexion) clearTimeout(this.reconexion)
    if (this.sondeo) clearInterval(this.sondeo)
    this.reconexion = null
    this.sondeo = null
    this.pendientes.clear()
  }

  private conectar(): void {
    if (this.cerrado) return
    const fuente = this.op.crearFuente(urlEventos(this.op.canales))
    this.fuente = fuente
    fuente.onopen = () => {
      this.intentos = 0
    }
    fuente.onerror = () => {
      // EventSource reintenta solo y sin espera creciente: se cierra y se reconecta a mano.
      fuente.close()
      if (this.fuente === fuente) this.programarReconexion()
    }
    for (const tipo of TIPOS) {
      fuente.addEventListener(tipo, (e) => this.recibir(tipo, e.data))
    }
  }

  private programarReconexion(inmediata = false): void {
    if (this.cerrado) return
    this.fuente = null
    const espera = inmediata ? 0 : esperaReconexion(this.intentos++, this.op.azar)
    this.reconexion = setTimeout(() => this.conectar(), espera)
  }

  private recibir(tipo: TipoEvento, texto: string): void {
    let datos: Record<string, unknown>
    try {
      datos = JSON.parse(texto) as Record<string, unknown>
    } catch {
      return
    }
    const canal = typeof datos.canal === 'string' ? datos.canal : ''
    if (tipo === 'resincronizar') {
      this.resincronizar(canal)
      return
    }
    if (tipo === 'fin') {
      const motivo = String(datos.motivo ?? '')
      this.fuente?.close()
      if (motivo === 'duracion_maxima') {
        this.intentos = 0
        this.programarReconexion(true)
      } else {
        this.cerrar()
        this.op.alFin?.(motivo, canal)
      }
      return
    }
    const mensaje: MensajeVivo = { tipo, canal, datos }
    const espera = this.pendientes.get(canal)
    if (espera) espera.push(mensaje)
    else this.op.alMensaje(mensaje)
  }

  private resincronizar(canal: string): void {
    if (this.pendientes.has(canal)) return
    this.pendientes.set(canal, [])
    this.op
      .instantanea(canal)
      .then(() => {
        const guardados = this.pendientes.get(canal) ?? []
        this.pendientes.delete(canal)
        if (!this.cerrado) for (const m of guardados) this.op.alMensaje(m)
      })
      .catch(() => {
        // Sin instantánea no se aplica nada a ciegas: se guarda lo recibido y se reintenta.
        setTimeout(() => {
          const guardados = this.pendientes.get(canal)
          this.pendientes.delete(canal)
          if (this.cerrado) return
          this.resincronizar(canal)
          this.pendientes.get(canal)?.push(...(guardados ?? []))
        }, REINTENTO_INSTANTANEA_MS)
      })
  }
}

export interface EstadoAsiento {
  estado: string
  version: number
}

/**
 * Aplica `asientos.cambiados` de forma idempotente (regla 3): un cambio solo pisa el estado local
 * si su `version` es mayor. Devuelve un mapa nuevo y los ids que cambiaron.
 */
export function aplicarCambiosAsientos(
  local: ReadonlyMap<string, EstadoAsiento>,
  cambios: { asiento_id: string; estado: string; version: number }[],
): { mapa: Map<string, EstadoAsiento>; cambiados: string[] } {
  const mapa = new Map(local)
  const cambiados: string[] = []
  for (const c of cambios) {
    const actual = mapa.get(c.asiento_id)
    if (actual && actual.version >= c.version) continue
    mapa.set(c.asiento_id, { estado: c.estado, version: c.version })
    cambiados.push(c.asiento_id)
  }
  return { mapa, cambiados }
}
