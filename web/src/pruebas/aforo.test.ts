// Tablero de aforo del supervisor (E12 §3, E07 §8, E08 §3). Solo lógica pura.
import { describe, expect, it } from 'vitest'

import type { AforoFuncion, Lector } from '../api/tipos'
import {
  alertasNuevas,
  aplicarActualizado,
  aplicarAlerta,
  AVISO_CONTEO_INCOMPLETO,
  desdeRespuesta,
  horaConSegundos,
  ordenarLectores,
  porcentajeTexto,
  REFRESCO_LECTORES_MS,
} from '../areas/gestion/aforo/logica'

const funcion = (x: Partial<AforoFuncion>): AforoFuncion => ({
  funcion_id: 'f1',
  sala_numero: 5,
  pelicula_titulo: 'El vuelo del Kuntur',
  inicia_en: '2026-11-19T19:30:00-05:00',
  dentro: 0,
  capacidad: 150,
  porcentaje: 0,
  en_alerta: false,
  ...x,
})

const tablero = (...items: AforoFuncion[]) => desdeRespuesta({ items, conteo_completo: true })

describe('instantánea', () => {
  it('ordena por hora de inicio y por sala', () => {
    const t = desdeRespuesta({
      items: [
        funcion({ funcion_id: 'c', inicia_en: '2026-11-19T21:00:00-05:00', sala_numero: 1 }),
        funcion({ funcion_id: 'b', sala_numero: 7 }),
        funcion({ funcion_id: 'a', sala_numero: 2 }),
      ],
      conteo_completo: false,
    })
    expect(t.items.map((f) => f.funcion_id)).toEqual(['a', 'b', 'c'])
    expect(t.conteoCompleto).toBe(false)
  })
})

describe('aforo.actualizado', () => {
  it('cambia dentro, capacidad y porcentaje de esa función y nada más', () => {
    const t = tablero(funcion({}), funcion({ funcion_id: 'f2', sala_numero: 6 }))
    const r = aplicarActualizado(t, { canal: 'aforo:s', funcion_id: 'f1', dentro: 2, capacidad: 150, porcentaje: 1.3 })
    expect(r.desconocida).toBe(false)
    expect(r.tablero.items[0]).toMatchObject({ dentro: 2, porcentaje: 1.3, en_alerta: false })
    expect(r.tablero.items[1]).toBe(t.items[1])
  })

  it('no recalcula la alerta: aunque pase el 90 %, en_alerta solo lo cambia el servidor', () => {
    const r = aplicarActualizado(tablero(funcion({})), { funcion_id: 'f1', dentro: 140, capacidad: 150, porcentaje: 93.3 })
    expect(r.tablero.items[0]!.en_alerta).toBe(false)
  })

  it('una función que no está pide la instantánea', () => {
    const t = tablero(funcion({}))
    const r = aplicarActualizado(t, { funcion_id: 'nueva', dentro: 1, capacidad: 100, porcentaje: 1 })
    expect(r).toEqual({ tablero: t, desconocida: true })
  })

  it('un mensaje mal formado no cambia nada', () => {
    const t = tablero(funcion({}))
    expect(aplicarActualizado(t, { funcion_id: 'f1', dentro: 'x' })).toEqual({ tablero: t, desconocida: false })
    expect(aplicarActualizado(t, {})).toEqual({ tablero: t, desconocida: false })
  })
})

describe('aforo.alerta', () => {
  it('marca la función y arma el anuncio con texto, no solo color', () => {
    const r = aplicarAlerta(tablero(funcion({})), { funcion_id: 'f1', sala_numero: 5, dentro: 135, capacidad: 150, porcentaje: 90 })
    expect(r.tablero.items[0]).toMatchObject({ en_alerta: true, dentro: 135 })
    expect(r.anuncio).toBe('Alerta de aforo: la sala 5 llegó al 90 % (135 de 150 personas).')
  })

  it('de una función que no está: anuncia y pide la instantánea', () => {
    const r = aplicarAlerta(tablero(), { funcion_id: 'x', sala_numero: 3, dentro: 90, capacidad: 100, porcentaje: 90 })
    expect(r.desconocida).toBe(true)
    expect(r.anuncio).toMatch(/sala 3/)
  })

  it('una instantánea que trae una alerta nueva también se anuncia (si el evento se perdió)', () => {
    const antes = tablero(funcion({}))
    const despues = tablero(funcion({ en_alerta: true, dentro: 136, porcentaje: 90.7 }))
    expect(alertasNuevas(antes, despues)).toBe('Alerta de aforo: la sala 5 llegó al 90.7 % (136 de 150 personas).')
    expect(alertasNuevas(despues, despues)).toBe('')
    // La primera carga no anuncia: la marca se ve en la tabla.
    expect(alertasNuevas(null, despues)).toBe('')
  })
})

describe('formatos y lectores', () => {
  it('porcentaje del servidor con un decimal', () => {
    expect(porcentajeTexto(0)).toBe('0 %')
    expect(porcentajeTexto(66.6667)).toBe('66.7 %')
  })

  it('hora con segundos en Lima, o "nunca"', () => {
    expect(horaConSegundos('2026-11-20T04:15:07Z')).toBe('11:15:07 p. m.')
    expect(horaConSegundos(null)).toBe('nunca')
    expect(horaConSegundos('basura')).toBe('nunca')
  })

  it('primero los lectores sin conexión y con pendientes', () => {
    const l = (nombre: string, en_linea: boolean, pendientes_reportados = 0): Lector => ({
      dispositivo_id: nombre, nombre, en_linea, pendientes_reportados, ultimo_latido_en: null, ultima_sincronizacion_en: null,
    })
    expect(ordenarLectores([l('B', true), l('A', true, 3), l('C', false)]).map((x) => x.nombre)).toEqual(['C', 'A', 'B'])
  })

  it('los lectores se refrescan entre 15 y 30 s y el aviso dice lo que pide la tarea', () => {
    expect(REFRESCO_LECTORES_MS).toBeGreaterThanOrEqual(15_000)
    expect(REFRESCO_LECTORES_MS).toBeLessThanOrEqual(30_000)
    expect(AVISO_CONTEO_INCOMPLETO).toBe('El conteo puede estar incompleto, hay lectores sin sincronizar.')
  })
})
