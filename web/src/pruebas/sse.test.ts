import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { aplicarCambiosAsientos, CanalesEnVivo, esperaReconexion, urlEventos, type FuenteEventos, type MensajeVivo } from '../api/sse'

class FuenteFalsa implements FuenteEventos {
  static creadas: FuenteFalsa[] = []
  oyentes = new Map<string, (e: MessageEvent<string>) => void>()
  onerror: ((e: Event) => void) | null = null
  onopen: ((e: Event) => void) | null = null
  cerrada = false
  constructor(readonly url: string) {
    FuenteFalsa.creadas.push(this)
  }
  addEventListener(tipo: string, fn: (e: MessageEvent<string>) => void) {
    this.oyentes.set(tipo, fn)
  }
  close() {
    this.cerrada = true
  }
  emitir(tipo: string, datos: object) {
    this.oyentes.get(tipo)?.({ data: JSON.stringify(datos) } as MessageEvent<string>)
  }
}

const ultima = () => FuenteFalsa.creadas[FuenteFalsa.creadas.length - 1]!

describe('protocolo del cliente SSE (E08 §3.3)', () => {
  let aplicados: MensajeVivo[]
  let instantaneas: string[]
  let resolver: (() => void) | null
  let fines: string[]

  function abrir(extra: Partial<ConstructorParameters<typeof CanalesEnVivo>[0]> = {}) {
    const vivo = new CanalesEnVivo({
      canales: ['funcion:f1', 'compra:c1'],
      instantanea: (canal) => {
        instantaneas.push(canal)
        return new Promise<void>((r) => {
          resolver = r
        })
      },
      alMensaje: (m) => aplicados.push(m),
      alFin: (motivo) => fines.push(motivo),
      crearFuente: (url) => new FuenteFalsa(url),
      azar: () => 0.5,
      ahoraVisible: () => true,
      ...extra,
    })
    vivo.abrir()
    return vivo
  }

  beforeEach(() => {
    vi.useFakeTimers()
    FuenteFalsa.creadas = []
    aplicados = []
    instantaneas = []
    resolver = null
    fines = []
  })
  afterEach(() => vi.useRealTimers())

  it('se suscribe a los canales en una sola conexión', () => {
    abrir()
    expect(ultima().url).toBe(urlEventos(['funcion:f1', 'compra:c1']))
    expect(ultima().url).toBe('/api/v1/eventos?canal=funcion%3Af1&canal=compra%3Ac1')
  })

  it('resincronizar pide la instantánea y guarda lo que llega mientras tanto (reglas 1 y 2)', async () => {
    abrir()
    ultima().emitir('resincronizar', { canal: 'funcion:f1', motivo: 'conexion' })
    expect(instantaneas).toEqual(['funcion:f1'])
    ultima().emitir('asientos.cambiados', { canal: 'funcion:f1', cambios: [{ asiento_id: 'a', estado: 'apartado', version: 2 }] })
    ultima().emitir('compra.actualizada', { canal: 'compra:c1', estado: 'pagando' })
    // El de compra no espera: su canal no se está resincronizando.
    expect(aplicados.map((m) => m.tipo)).toEqual(['compra.actualizada'])
    resolver!()
    await vi.runAllTicks()
    await Promise.resolve()
    expect(aplicados.map((m) => m.tipo)).toEqual(['compra.actualizada', 'asientos.cambiados'])
  })

  it('una instantánea que falla se reintenta y no se aplican mensajes a ciegas', async () => {
    let fallar = true
    abrir({
      instantanea: async (canal) => {
        instantaneas.push(canal)
        if (fallar) throw new Error('sin red')
      },
    })
    ultima().emitir('resincronizar', { canal: 'funcion:f1' })
    ultima().emitir('funcion.agotada', { canal: 'funcion:f1' })
    await vi.advanceTimersByTimeAsync(0)
    expect(aplicados).toEqual([])
    fallar = false
    await vi.advanceTimersByTimeAsync(2_000)
    expect(instantaneas).toEqual(['funcion:f1', 'funcion:f1'])
    expect(aplicados.map((m) => m.tipo)).toEqual(['funcion.agotada'])
  })

  it('al cortarse reconecta con espera exponencial hasta 15 s (regla 4)', async () => {
    abrir({ sondeoMs: 0 })
    const esperas: number[] = []
    for (let i = 0; i < 6; i++) {
      const antes = FuenteFalsa.creadas.length
      ultima().onerror?.(new Event('error'))
      expect(FuenteFalsa.creadas[antes - 1]!.cerrada).toBe(true)
      let ms = 0
      while (FuenteFalsa.creadas.length === antes) {
        await vi.advanceTimersByTimeAsync(250)
        ms += 250
      }
      esperas.push(ms)
    }
    // Con azar = 0,5 la espera es 3/4 de la base: 1, 2, 4, 8, 15, 15 s.
    expect(esperas).toEqual([750, 1500, 3000, 6000, 11250, 11250])
  })

  it('al abrir de nuevo, la espera vuelve a empezar', async () => {
    abrir({ sondeoMs: 0 })
    ultima().onerror?.(new Event('error'))
    await vi.advanceTimersByTimeAsync(1_000)
    ultima().onerror?.(new Event('error'))
    await vi.advanceTimersByTimeAsync(2_000)
    ultima().onopen?.(new Event('open'))
    const antes = FuenteFalsa.creadas.length
    ultima().onerror?.(new Event('error'))
    await vi.advanceTimersByTimeAsync(750)
    expect(FuenteFalsa.creadas.length).toBe(antes + 1)
  })

  it('fin por duracion_maxima reconecta de inmediato; pase_vencido no (regla 6)', async () => {
    abrir({ sondeoMs: 0 })
    ultima().emitir('fin', { canal: 'funcion:f1', motivo: 'duracion_maxima' })
    await vi.advanceTimersByTimeAsync(0)
    expect(FuenteFalsa.creadas).toHaveLength(2)
    ultima().emitir('fin', { canal: 'funcion:f1', motivo: 'pase_vencido' })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(FuenteFalsa.creadas).toHaveLength(2)
    expect(ultima().cerrada).toBe(true)
    expect(fines).toEqual(['pase_vencido'])
  })

  it('sondeo de la instantánea del mapa cada 30 s solo si la pantalla se ve (regla 5)', async () => {
    let visible = true
    abrir({ instantanea: async (c) => void instantaneas.push(c), ahoraVisible: () => visible })
    await vi.advanceTimersByTimeAsync(30_000)
    expect(instantaneas).toEqual(['funcion:f1'])
    visible = false
    await vi.advanceTimersByTimeAsync(30_000)
    expect(instantaneas).toEqual(['funcion:f1'])
  })

  it('cerrar detiene todo', async () => {
    const vivo = abrir()
    vivo.cerrar()
    expect(ultima().cerrada).toBe(true)
    ultima().onerror?.(new Event('error'))
    await vi.advanceTimersByTimeAsync(60_000)
    expect(FuenteFalsa.creadas).toHaveLength(1)
  })
})

describe('esperaReconexion', () => {
  it('queda entre la mitad y el total de la base, con tope de 15 s', () => {
    expect(esperaReconexion(0, () => 0)).toBe(500)
    expect(esperaReconexion(0, () => 1)).toBe(1000)
    expect(esperaReconexion(3, () => 1)).toBe(8000)
    expect(esperaReconexion(10, () => 1)).toBe(15_000)
  })
})

describe('asientos.cambiados es idempotente por versión (regla 3)', () => {
  it('solo aplica versiones mayores', () => {
    const local = new Map([['a', { estado: 'libre', version: 3 }]])
    const { mapa, cambiados } = aplicarCambiosAsientos(local, [
      { asiento_id: 'a', estado: 'apartado', version: 3 },
      { asiento_id: 'a', estado: 'vendido', version: 2 },
      { asiento_id: 'b', estado: 'apartado', version: 1 },
    ])
    expect(mapa.get('a')).toEqual({ estado: 'libre', version: 3 })
    expect(mapa.get('b')).toEqual({ estado: 'apartado', version: 1 })
    expect(cambiados).toEqual(['b'])
    expect(local.get('b')).toBeUndefined()
    // Aplicar dos veces el mismo mensaje no cambia nada.
    expect(aplicarCambiosAsientos(mapa, [{ asiento_id: 'b', estado: 'apartado', version: 1 }]).cambiados).toEqual([])
  })
})
