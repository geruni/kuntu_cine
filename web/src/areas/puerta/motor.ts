// Motor del lector (E09 §10.2): verifica el QR, decide con el servidor o sin conexión, encola,
// sincroniza y mantiene el manifiesto y los latidos. No sabe de React: la pantalla se suscribe.
// La red y el almacén llegan de fuera para poder probarlo sin navegador.
//
// Nunca se registran en consola tokens, cuerpos ni datos de la entrada.
import { ErrorApi } from '../../api/cliente'
import type { Dispositivo, Manifiesto, ResultadoSincronizacion, ResultadoValidacion } from '../../api/tipos'
import {
  aplicarCambios,
  desdeManifiesto,
  cambiosDeServidor,
  confirmados,
  decidirSinConexion,
  formatoHlc,
  loteParaSincronizar,
  MOTIVOS,
  pendienteBienFormado,
  siguienteHlc,
  verificarSinConexion,
  type Cambios,
  type EstadoLocal,
  type FuncionLocal,
  type Hlc,
  type Motivo,
  type Pendiente,
  type TipoValidacion,
} from './decision'
import type { DatosResultado } from './textos'
import { llavesDesde, verificarToken, type CargaQR } from './token'
import type { Guardado, SesionLector } from './almacen'

/** E09 §10.2: sin respuesta en 700 ms, se sigue sin conexión. */
export const LIMITE_VALIDACION_MS = 700
export const CADA_LATIDO_MS = 20_000
export const CADA_MANIFIESTO_MS = 30_000
const CADA_REINTENTO_MS = 5_000

export interface PedidoValidacion {
  id: string
  dispositivo_id: string
  tipo: TipoValidacion
  token_qr: string
  funciones_activas: string[]
  ocurrida_en: string
  hlc: string
}

export interface Red {
  validar(cuerpo: PedidoValidacion, senal: AbortSignal): Promise<ResultadoValidacion>
  sincronizar(cuerpo: { dispositivo_id: string; validaciones: Pendiente[] }): Promise<ResultadoSincronizacion>
  latido(cuerpo: { dispositivo_id: string; pendientes: number; funciones_activas: string[] }): Promise<void>
  manifiesto(funcionIds: string[]): Promise<Manifiesto>
  llaves(senal: AbortSignal): Promise<{ kid: string; clave_publica: string }[]>
}

export interface Persistencia {
  registrarDecision(cambios: Cambios | null, pendiente: Pendiente | null, hlc: Hlc | null): Promise<void>
  borrarPendientes(ids: readonly string[]): Promise<void>
  guardarManifiesto(
    sesion: SesionLector,
    funciones: readonly FuncionLocal[],
    llaves: readonly { kid: string; clave_publica: string }[],
  ): Promise<void>
}

export interface Entorno {
  red: Red
  persistencia: Persistencia
  reloj?: () => number
  navegadorEnLinea?: () => boolean
  uuid?: () => string
}

export interface Instantanea {
  enLinea: boolean
  pendientes: number
  /** Algo que la persona debe saber (p. ej. la sesión terminó y los pendientes no suben). */
  problema: string | null
}

export interface Lectura {
  datos: DatosResultado
  origen: 'servidor' | 'local'
}

const esMotivo = (m: string | null): m is Motivo => m !== null && (MOTIVOS as readonly string[]).includes(m)

/** ¿La falla es de la red (o del servidor caído) y no una respuesta de negocio? */
const esFallaDeRed = (e: unknown) => !(e instanceof ErrorApi) || e.estado >= 500

function problemaDe(e: unknown): string {
  if (e instanceof ErrorApi) {
    if (e.codigo === 'NO_AUTENTICADO' || e.codigo === 'MFA_REQUERIDO') {
      return 'Tu sesión terminó: el lector sigue validando, pero los pendientes se enviarán cuando vuelvas a ingresar.'
    }
    if (e.codigo === 'NO_ENCONTRADO') return 'El servidor no reconoce este lector. Avisa al supervisor.'
    if (e.codigo === 'SIN_PERMISO') return 'Tu cuenta no puede validar en esta sede. Avisa al supervisor.'
  }
  return 'El servidor no aceptó los pendientes. El lector sigue validando; avisa al supervisor.'
}

export class MotorLector {
  private readonly dispositivo: Dispositivo
  private readonly e: Required<Entorno>
  private estado: EstadoLocal
  private sesion: SesionLector
  private llaves: Map<string, Uint8Array>
  private hlc: Hlc | null
  private pendientes: Pendiente[]
  private falla = false
  private problema: string | null = null
  private foto: Instantanea
  private readonly oyentes = new Set<() => void>()
  private sincronizando: Promise<boolean> | null = null
  private parar: (() => void) | null = null
  private enLineaAntes: boolean

  constructor(dispositivo: Dispositivo, guardado: Guardado & { sesion: SesionLector }, entorno: Entorno) {
    this.dispositivo = dispositivo
    this.e = {
      reloj: () => Date.now(),
      navegadorEnLinea: () => (typeof navigator === 'undefined' ? true : navigator.onLine),
      uuid: () => crypto.randomUUID(),
      ...entorno,
    }
    this.estado = guardado.estado
    this.sesion = guardado.sesion
    this.llaves = llavesDesde(guardado.llaves)
    this.hlc = guardado.hlc
    this.pendientes = guardado.pendientes
    this.enLineaAntes = this.enLinea()
    this.foto = this.armarFoto()
  }

  // --- suscripción (useSyncExternalStore) ---
  suscribir = (oyente: () => void) => {
    this.oyentes.add(oyente)
    return () => this.oyentes.delete(oyente)
  }

  instantanea = () => this.foto

  private armarFoto(): Instantanea {
    return { enLinea: this.enLinea(), pendientes: this.pendientes.length, problema: this.problema }
  }

  private avisar() {
    const nueva = this.armarFoto()
    const f = this.foto
    if (nueva.enLinea === f.enLinea && nueva.pendientes === f.pendientes && nueva.problema === f.problema) return
    this.foto = nueva
    for (const o of this.oyentes) o()
  }

  enLinea(): boolean {
    return this.e.navegadorEnLinea() && !this.falla
  }

  private marcarFalla() {
    this.falla = true
    this.avisar()
  }

  private marcarExito() {
    this.falla = false
    this.avisar()
  }

  get funcionesActivas(): readonly string[] {
    return this.sesion.activas
  }

  get funciones(): FuncionLocal[] {
    return this.sesion.activas.map((id) => this.estado.manifiesto[id]).filter((f): f is FuncionLocal => f !== undefined)
  }

  private avanzarHlc(ahora: number): string {
    this.hlc = siguienteHlc(this.hlc, ahora, this.sesion.servidorMs)
    return formatoHlc(this.hlc, this.dispositivo.id)
  }

  /** Una lectura de QR, de principio a fin (E09 §10.2). Devuelve qué mostrar. */
  async procesar(texto: string, tipo: TipoValidacion): Promise<Lectura> {
    const ahora = this.e.reloj()
    let verificado = await verificarToken(texto, this.llaves)
    // Un `kid` que no conocemos puede ser una llave nueva: con red, se piden las llaves una vez.
    if (!verificado.ok && verificado.motivo === 'FIRMA_INVALIDA' && verificado.kid && !this.llaves.has(verificado.kid) && this.enLinea()) {
      if (await this.refrescarLlaves()) verificado = await verificarToken(texto, this.llaves)
    }
    const id = this.e.uuid()
    const hlc = this.avanzarHlc(ahora)
    const ocurrida = new Date(ahora).toISOString()

    if (!verificado.ok) {
      // Paso 1: el rechazo es local. Se encola para que el servidor también lo registre.
      await this.encolar(null, { id, tipo, entrada_id: null, funcion_id: null, resultado: 'rechazada', motivo_rechazo: verificado.motivo, ocurrida_en: ocurrida, hlc })
      return { origen: 'local', datos: this.datos(tipo, null, 'rechazada', verificado.motivo) }
    }
    const carga = verificado.carga

    if (this.enLinea()) {
      const control = new AbortController()
      const reloj = setTimeout(() => control.abort(), LIMITE_VALIDACION_MS)
      try {
        const r = await this.e.red.validar(
          { id, dispositivo_id: this.dispositivo.id, tipo, token_qr: texto, funciones_activas: [...this.sesion.activas], ocurrida_en: ocurrida, hlc },
          control.signal,
        )
        this.marcarExito()
        return await this.conRespuesta(r, tipo, carga, ahora)
      } catch (e) {
        // Sin respuesta (o el servidor caído): se sigue sin conexión con el mismo id y el mismo hlc,
        // así un envío que sí llegó queda como `ya_registrada` al sincronizar.
        if (esFallaDeRed(e)) this.marcarFalla()
        else {
          this.problema = problemaDe(e)
          this.avisar()
        }
      } finally {
        clearTimeout(reloj)
      }
    }

    const d = decidirSinConexion(this.estado, carga, tipo, ahora)
    const aceptada = d.resultado === 'aceptada'
    await this.encolar(aceptada ? d.cambios : null, {
      id,
      tipo,
      entrada_id: carga.e,
      funcion_id: carga.f,
      resultado: d.resultado,
      motivo_rechazo: aceptada ? null : d.motivo,
      ocurrida_en: ocurrida,
      hlc,
    })
    return {
      origen: 'local',
      datos: {
        ...this.datos(tipo, carga, d.resultado, aceptada ? null : d.motivo),
        usadaEnMs: !aceptada && d.usadaEnMs !== undefined ? d.usadaEnMs : null,
        verificar: aceptada && tipo !== 'salida' ? verificarSinConexion(this.estado, carga) : null,
      },
    }
  }

  private datos(tipo: TipoValidacion, carga: CargaQR | null, resultado: 'aceptada' | 'rechazada', motivo: Motivo | null): DatosResultado {
    return {
      tipo,
      resultado,
      motivo,
      asiento: carga?.a ?? null,
      sala: carga?.l ?? null,
      iniciaEn: carga ? carga.i * 1000 : null,
      sedeCodigo: carga?.s ?? null,
      usadaEnMs: null,
      verificar: null,
    }
  }

  private async conRespuesta(r: ResultadoValidacion, tipo: TipoValidacion, carga: CargaQR, ahora: number): Promise<Lectura> {
    const aceptada = r.resultado === 'aceptada'
    const previa = this.estado.usadas[carga.e]
    const cambios = cambiosDeServidor(tipo, carga, aceptada, previa, ahora)
    if (cambios) this.estado = aplicarCambios(this.estado, cambios)
    await this.e.persistencia.registrarDecision(cambios, null, this.hlc)
    const motivo = aceptada ? null : esMotivo(r.motivo_rechazo) ? r.motivo_rechazo : 'QR_ILEGIBLE'
    return {
      origen: 'servidor',
      datos: {
        tipo,
        resultado: r.resultado,
        motivo,
        asiento: r.entrada?.asiento_etiqueta ?? carga.a,
        sala: r.entrada?.sala_numero ?? carga.l,
        iniciaEn: r.entrada?.inicia_en ?? carga.i * 1000,
        sedeCodigo: carga.s,
        usadaEnMs: motivo === 'ENTRADA_YA_USADA' && previa ? previa.en_ms : null,
        verificar:
          aceptada && tipo !== 'salida' && r.verificar
            ? { documento: r.verificar.documento, documentoTexto: r.verificar.documento_texto, edad18: r.verificar.edad_18 }
            : null,
      },
    }
  }

  private async encolar(cambios: Cambios | null, pendiente: Pendiente): Promise<void> {
    if (cambios) this.estado = aplicarCambios(this.estado, cambios)
    this.pendientes = [...this.pendientes, pendiente]
    await this.e.persistencia.registrarDecision(cambios, pendiente, this.hlc)
    this.avisar()
    // Con red (p. ej. un QR falso rechazado aquí), sube enseguida.
    if (this.enLinea()) setTimeout(() => void this.sincronizar(), 300)
  }

  private async refrescarLlaves(): Promise<boolean> {
    const control = new AbortController()
    const reloj = setTimeout(() => control.abort(), LIMITE_VALIDACION_MS)
    try {
      const lista = await this.e.red.llaves(control.signal)
      const mapa = llavesDesde(lista)
      if (mapa.size === 0) return false
      this.llaves = new Map([...this.llaves, ...mapa])
      return true
    } catch (e) {
      if (esFallaDeRed(e)) this.marcarFalla()
      return false
    } finally {
      clearTimeout(reloj)
    }
  }

  /**
   * E09 §10.2: en lotes de hasta 500, en orden de `hlc`; se borra solo lo confirmado. Una sola a la
   * vez. Devuelve si quedó todo enviado.
   */
  sincronizar(): Promise<boolean> {
    if (!this.sincronizando) {
      this.sincronizando = this.enviarPendientes().finally(() => {
        this.sincronizando = null
      })
    }
    return this.sincronizando
  }

  private async enviarPendientes(): Promise<boolean> {
    for (;;) {
      const enviables = this.pendientes.filter((p) => pendienteBienFormado(p, this.dispositivo.id))
      const lote = loteParaSincronizar(enviables)
      if (lote.length === 0) {
        if (this.pendientes.length > 0) {
          this.problema = 'Hay validaciones guardadas que no se pueden enviar. Avisa al supervisor.'
          this.avisar()
        }
        return this.pendientes.length === 0
      }
      let r: ResultadoSincronizacion
      try {
        r = await this.e.red.sincronizar({ dispositivo_id: this.dispositivo.id, validaciones: lote })
      } catch (e) {
        if (esFallaDeRed(e)) this.marcarFalla()
        else {
          this.problema = problemaDe(e)
          this.avisar()
        }
        return false
      }
      const ids = confirmados(lote, r.resultados)
      await this.e.persistencia.borrarPendientes(ids)
      const borrar = new Set(ids)
      this.pendientes = this.pendientes.filter((p) => !borrar.has(p.id))
      this.problema = null
      this.marcarExito()
      if (ids.length === 0) return false
    }
  }

  async latido(): Promise<boolean> {
    try {
      await this.e.red.latido({
        dispositivo_id: this.dispositivo.id,
        pendientes: this.pendientes.length,
        funciones_activas: [...this.sesion.activas],
      })
      this.marcarExito()
      return true
    } catch (e) {
      if (esFallaDeRed(e)) this.marcarFalla()
      return false
    }
  }

  async actualizarManifiesto(): Promise<boolean> {
    try {
      const m = await this.e.red.manifiesto([...this.sesion.activas])
      const { funciones, sesion } = desdeManifiesto(m, this.sesion.activas)
      await this.e.persistencia.guardarManifiesto(sesion, funciones, m.llaves)
      this.sesion = sesion
      this.estado = {
        ...this.estado,
        sedeCodigo: sesion.sedeCodigo,
        abreMinAntes: sesion.abreMinAntes,
        cierraMinDespues: sesion.cierraMinDespues,
        manifiesto: Object.fromEntries(funciones.map((f) => [f.id, f])),
      }
      this.llaves = llavesDesde(m.llaves)
      this.marcarExito()
      return true
    } catch (e) {
      if (esFallaDeRed(e)) this.marcarFalla()
      return false
    }
  }

  /** Al volver la red: primero los pendientes, después latido y manifiesto. */
  async reconectar(): Promise<void> {
    const ok = this.pendientes.length > 0 ? await this.sincronizar() : await this.latido()
    if (ok || this.enLinea()) {
      await this.latido()
      await this.actualizarManifiesto()
    }
  }

  /** Arranca el mantenimiento (E09 §10.2). Devuelve la función que lo detiene. */
  iniciar(): () => void {
    if (this.parar) return this.parar
    const alVolver = () => {
      // El navegador dice que volvió la red: se prueba enseguida, empezando por los pendientes.
      this.falla = false
      this.enLineaAntes = this.enLinea()
      this.avisar()
      void this.reconectar()
    }
    const alIrse = () => {
      this.enLineaAntes = false
      this.avisar()
    }
    window.addEventListener('online', alVolver)
    window.addEventListener('offline', alIrse)
    // Por si el navegador no avisa el cambio con un evento: se mira cada segundo.
    const vigia = setInterval(() => {
      const ahora = this.enLinea()
      if (ahora === this.enLineaAntes) return
      this.enLineaAntes = ahora
      this.avisar()
      if (ahora) void this.reconectar()
    }, 1000)
    // Con una falla de red y el navegador "en línea", se reintenta cada 5 s.
    const reintento = setInterval(() => {
      if (this.falla && this.e.navegadorEnLinea()) void this.reconectar()
    }, CADA_REINTENTO_MS)
    const latido = setInterval(() => {
      if (this.enLinea()) void this.latido()
    }, CADA_LATIDO_MS)
    const manifiesto = setInterval(() => {
      if (this.enLinea()) void this.actualizarManifiesto()
    }, CADA_MANIFIESTO_MS)
    if (this.enLinea()) void this.reconectar()
    this.parar = () => {
      window.removeEventListener('online', alVolver)
      window.removeEventListener('offline', alIrse)
      clearInterval(vigia)
      clearInterval(reintento)
      clearInterval(latido)
      clearInterval(manifiesto)
      this.parar = null
    }
    return this.parar
  }
}
