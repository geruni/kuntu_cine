// Lógica de la sala de espera (T-038): reglas del cliente 1 a 6 de E07 §5, sondeo con aleatoriedad
// (con semilla), reintentos silenciosos (E09 §6.6) y anuncios para lectores de pantalla (E12 §5).
import { describe, expect, it } from 'vitest'

import { ErrorApi, SinConexion, segundosDeReintento } from '../api/cliente'
import type { EstadoFila } from '../api/tipos'
import {
  ANUNCIO_CADA_MS,
  conSemilla,
  debeAnunciar,
  desfaseServidor,
  DISPERSION_APERTURA_MS,
  esperaEstimadaSeg,
  intervaloSondeoMs,
  objetivoApertura,
  posicion,
  REINTENTO_POR_OMISION_MS,
  reintentoMs,
  siguientePaso,
  textoAnuncio,
  textoEspera,
  vistaDe,
  type Situacion,
} from '../areas/cliente/fila/logica'
import { rutaFila } from '../areas/cliente/fila/turno'

const ABRE = '2026-11-17T10:00:00-05:00'
const ABRE_MS = Date.parse(ABRE)

function fila(extra: Partial<EstadoFila> = {}): EstadoFila {
  return {
    ambito: 'preventa-1',
    estado: 'abierta',
    en_pausa: false,
    abre_en: ABRE,
    admitidos_hasta: 100,
    ritmo_por_min: 60,
    sondeo_seg: 6,
    generado_en: '2026-11-17T10:05:00-05:00',
    ...extra,
  }
}

function situacion(extra: Partial<Situacion> = {}): Situacion {
  return {
    estadoTurno: 'en_espera',
    ordinal: 130,
    fila: fila(),
    ahoraMs: ABRE_MS + 300_000,
    objetivoAperturaMs: null,
    trasMio: false,
    ...extra,
  }
}

const fijo = (v: number) => () => v

describe('regla 1: posición y espera estimada', () => {
  it('posicion = max(0, ordinal − admitidos_hasta)', () => {
    expect(posicion(130, 100)).toBe(30)
    expect(posicion(100, 100)).toBe(0)
    expect(posicion(90, 100)).toBe(0)
  })

  it('espera = posicion / ritmo × 60 segundos', () => {
    expect(esperaEstimadaSeg(30, 60)).toBe(30)
    expect(esperaEstimadaSeg(1000, 500)).toBe(120)
    expect(esperaEstimadaSeg(4, 6)).toBe(40)
    expect(esperaEstimadaSeg(10, 0)).toBeNull()
  })

  it('la espera siempre lleva número y unidad (lo que busca la E2E)', () => {
    const conUnidad = /\d+\s*(s\b|seg|min|h\b)/
    for (const s of [0, 5, 9.9, 10, 31, 59, 60, 89, 150, 3599, 3600, 3900, 7200]) expect(textoEspera(s)).toMatch(conUnidad)
    expect(textoEspera(40)).toBe('unos 40 s')
    expect(textoEspera(31)).toBe('unos 40 s')
    expect(textoEspera(150)).toBe('unos 3 min')
    expect(textoEspera(3900)).toBe('cerca de 1 h 5 min')
    expect(textoEspera(null)).not.toMatch(/\d/)
  })

  it('la vista calcula posición y espera desde el turno y el estado', () => {
    const v = vistaDe('en_espera', 104, fila({ admitidos_hasta: 100, ritmo_por_min: 6 }))
    expect(v).toEqual({ tipo: 'espera', posicion: 4, espera: 'unos 40 s' })
    expect(vistaDe('en_espera', 104, fila({ en_pausa: true })).tipo).toBe('pausa')
    expect(vistaDe('en_espera', 90, fila()).tipo).toBe('entrando')
    expect(vistaDe('antes_de_apertura', null, fila({ estado: 'programada' })).tipo).toBe('previa')
  })
})

describe('regla 2: sondeo de GET …/estado cada sondeo_seg ± 1 s', () => {
  it('queda entre sondeo − 1 y sondeo + 1 s y varía con el azar', () => {
    const azar = conSemilla(42)
    const valores = Array.from({ length: 500 }, () => intervaloSondeoMs(6, azar))
    expect(Math.min(...valores)).toBeGreaterThanOrEqual(5000)
    expect(Math.max(...valores)).toBeLessThanOrEqual(7000)
    expect(new Set(valores).size).toBeGreaterThan(100)
    const media = valores.reduce((a, b) => a + b, 0) / valores.length
    expect(media).toBeGreaterThan(5800)
    expect(media).toBeLessThan(6200)
  })

  it('la misma semilla da la misma secuencia; otra semilla, otra', () => {
    const a = conSemilla(7)
    const b = conSemilla(7)
    const c = conSemilla(8)
    const sa = Array.from({ length: 20 }, () => intervaloSondeoMs(6, a))
    expect(Array.from({ length: 20 }, () => intervaloSondeoMs(6, b))).toEqual(sa)
    expect(Array.from({ length: 20 }, () => intervaloSondeoMs(6, c))).not.toEqual(sa)
  })

  it('nunca baja de 1 s (sondeo_seg = 1 con el azar en el mínimo)', () => {
    expect(intervaloSondeoMs(1, fijo(0))).toBe(1000)
  })

  it('en espera consulta el estado, no turnos/mio', () => {
    const p = siguientePaso(situacion(), fijo(0.5))
    expect(p).toEqual({ tipo: 'estado', enMs: 6000 })
  })

  it('también en pausa (la posición no avanza, pero se sigue consultando)', () => {
    expect(siguientePaso(situacion({ fila: fila({ en_pausa: true }) }), fijo(0.5)).tipo).toBe('estado')
  })
})

describe('regla 3: admitidos_hasta ≥ ordinal → turnos/mio', () => {
  it('llama turnos/mio enseguida cuando lo alcanzan', () => {
    expect(siguientePaso(situacion({ ordinal: 100 }), fijo(0.5))).toEqual({ tipo: 'mio', enMs: 0 })
    expect(siguientePaso(situacion({ ordinal: 99 }), fijo(0.5))).toEqual({ tipo: 'mio', enMs: 0 })
  })

  it('si turnos/mio aún dice en_espera, espera un sondeo en lugar de repetir', () => {
    expect(siguientePaso(situacion({ ordinal: 100, trasMio: true }), fijo(0.5))).toEqual({ tipo: 'estado', enMs: 6000 })
  })

  it('admitido → mapa', () => {
    expect(siguientePaso(situacion({ estadoTurno: 'admitido' }), fijo(0.5))).toEqual({ tipo: 'mapa' })
  })
})

describe('regla 4: antes de la apertura', () => {
  it('el objetivo es abre_en + 0 a 10 s al azar', () => {
    const antes = ABRE_MS - 3600_000
    expect(objetivoApertura(ABRE, antes, fijo(0))).toBe(ABRE_MS)
    expect(objetivoApertura(ABRE, antes, fijo(0.999999))).toBe(ABRE_MS + DISPERSION_APERTURA_MS)
    const azar = conSemilla(3)
    for (let i = 0; i < 200; i++) {
      const o = objetivoApertura(ABRE, antes, azar)
      expect(o).toBeGreaterThanOrEqual(ABRE_MS)
      expect(o).toBeLessThanOrEqual(ABRE_MS + DISPERSION_APERTURA_MS)
    }
  })

  it('si ya pasó abre_en, se cuenta desde ahora', () => {
    expect(objetivoApertura(ABRE, ABRE_MS + 5000, fijo(0.5))).toBe(ABRE_MS + 10_000)
  })

  it('lejos de la apertura consulta el estado; cerca, turnos/mio a la hora del objetivo', () => {
    const base = { estadoTurno: 'antes_de_apertura' as const, ordinal: null, fila: fila({ estado: 'programada' }) }
    const lejos = situacion({ ...base, ahoraMs: ABRE_MS - 60_000, objetivoAperturaMs: ABRE_MS + 3000 })
    expect(siguientePaso(lejos, fijo(0.5))).toEqual({ tipo: 'estado', enMs: 6000 })
    const cerca = situacion({ ...base, ahoraMs: ABRE_MS - 1000, objetivoAperturaMs: ABRE_MS + 3000 })
    expect(siguientePaso(cerca, fijo(0.5))).toEqual({ tipo: 'mio', enMs: 4000 })
    const pasado = situacion({ ...base, ahoraMs: ABRE_MS + 9000, objetivoAperturaMs: ABRE_MS + 3000 })
    expect(siguientePaso(pasado, fijo(0.5))).toEqual({ tipo: 'mio', enMs: 0 })
  })

  it('si turnos/mio sigue en antes_de_apertura, reintenta a los 2 s (objetivo = ahora + 2 s)', () => {
    const s = situacion({
      estadoTurno: 'antes_de_apertura',
      ordinal: null,
      fila: fila({ estado: 'programada' }),
      ahoraMs: ABRE_MS,
      objetivoAperturaMs: ABRE_MS + 2000,
      trasMio: true,
    })
    expect(siguientePaso(s, fijo(0.5))).toEqual({ tipo: 'mio', enMs: 2000 })
  })
})

describe('regla 5 y 6: agotada, cerrada y general', () => {
  it('agotada → aviso y deja de consultar', () => {
    expect(siguientePaso(situacion({ fila: fila({ estado: 'agotada' }) }), fijo(0.5))).toEqual({ tipo: 'agotada' })
    // También desde la sala previa.
    const previa = situacion({ estadoTurno: 'antes_de_apertura', ordinal: null, fila: fila({ estado: 'agotada' }) })
    expect(siguientePaso(previa, fijo(0.5))).toEqual({ tipo: 'agotada' })
  })

  it('cerrada → al mapa (la función vuelve a general)', () => {
    expect(siguientePaso(situacion({ fila: fila({ estado: 'cerrada' }) }), fijo(0.5))).toEqual({ tipo: 'cerrada' })
  })

  it('admitido gana aunque el estado diga agotada (ya tiene su pase)', () => {
    expect(siguientePaso(situacion({ estadoTurno: 'admitido', fila: fila({ estado: 'agotada' }) }), fijo(0.5))).toEqual({
      tipo: 'mapa',
    })
  })

  it('general en espera (cupo lleno) se trata como cualquier fila abierta', () => {
    const general = fila({ ambito: 'general', abre_en: null, ritmo_por_min: 500, admitidos_hasta: 10 })
    expect(siguientePaso(situacion({ fila: general, ordinal: 20 }), fijo(0.5)).tipo).toBe('estado')
    expect(vistaDe('en_espera', 20, general).posicion).toBe(10)
  })
})

describe('reintentos silenciosos', () => {
  it('sin red: reintenta a los 5 s', () => {
    expect(reintentoMs(new SinConexion())).toBe(REINTENTO_POR_OMISION_MS)
  })

  it('503 con Retry-After (Redis caído, E09 §6.6): tras Retry-After', () => {
    expect(reintentoMs(new ErrorApi(503, 'ERROR_INTERNO', null, {}, 5))).toBe(5000)
    expect(reintentoMs(new ErrorApi(503, 'ERROR_INTERNO', null, {}, 12))).toBe(12_000)
  })

  it('502 del proxy sin cuerpo ni Retry-After, y 429: también en silencio', () => {
    expect(reintentoMs(new ErrorApi(502, 'ERROR_INTERNO', null, {}))).toBe(REINTENTO_POR_OMISION_MS)
    expect(reintentoMs(new ErrorApi(429, 'LIMITE_DE_PETICIONES', null, {}, 1))).toBe(1000)
    // Retry-After: 0 no se convierte en un bucle sin pausa.
    expect(reintentoMs(new ErrorApi(503, 'ERROR_INTERNO', null, {}, 0))).toBe(1000)
  })

  it('un error de negocio no se reintenta', () => {
    expect(reintentoMs(new ErrorApi(409, 'FILA_AGOTADA', null, {}))).toBeNull()
    expect(reintentoMs(new ErrorApi(404, 'NO_ENCONTRADO', null, {}))).toBeNull()
    expect(reintentoMs(new ErrorApi(401, 'NO_AUTENTICADO', null, {}))).toBeNull()
    expect(reintentoMs(new Error('otra cosa'))).toBeNull()
  })

  it('Retry-After en segundos o como fecha HTTP', () => {
    expect(segundosDeReintento('5')).toBe(5)
    expect(segundosDeReintento(null)).toBeNull()
    expect(segundosDeReintento('no')).toBeNull()
    const ahora = Date.parse('2026-11-17T15:00:00Z')
    expect(segundosDeReintento('Tue, 17 Nov 2026 15:00:07 GMT', ahora)).toBe(7)
  })
})

describe('hora del servidor y anuncios', () => {
  it('el desfase sale de generado_en', () => {
    const recibido = Date.parse('2026-11-17T15:05:02Z')
    expect(desfaseServidor('2026-11-17T10:05:00-05:00', recibido)).toBe(-2000)
    expect(desfaseServidor('basura', recibido)).toBe(0)
  })

  it('el anuncio dice posición y espera', () => {
    const t = textoAnuncio({ tipo: 'espera', posicion: 4, espera: 'unos 40 s' })
    expect(t).toMatch(/posición: 4/i)
    expect(t).toMatch(/espera estimada: unos 40 s/i)
  })

  it('no anuncia cada vez: solo si cambia el tipo o pasaron 30 s', () => {
    const v = { tipo: 'espera' as const, posicion: 4, espera: 'unos 40 s' }
    expect(debeAnunciar(null, v, 0)).toBe(true)
    expect(debeAnunciar({ tipo: 'espera', enMs: 0 }, v, 6000)).toBe(false)
    expect(debeAnunciar({ tipo: 'espera', enMs: 0 }, v, ANUNCIO_CADA_MS)).toBe(true)
    expect(debeAnunciar({ tipo: 'espera', enMs: 0 }, { ...v, tipo: 'pausa' }, 1000)).toBe(true)
  })

  it('la ruta de la sala lleva el ámbito y la función', () => {
    expect(rutaFila('preventa-0193', 'f 1')).toBe('/fila/preventa-0193?funcion=f%201')
  })
})
