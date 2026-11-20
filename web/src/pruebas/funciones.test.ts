import { describe, expect, it } from 'vitest'

import type { FuncionResumen } from '../api/tipos'
import { avisoDeButacas, faltaPara, nivelDeButacas, ocupacion, proximas } from '../areas/cliente/funciones'

const cupo = (libres: number, capacidad: number) => ({ libres, capacidad })

describe('nivelDeButacas y avisoDeButacas', () => {
  it.each([
    [cupo(0, 150), 'agotada', 'Sin butacas libres'],
    [cupo(1, 150), 'pocas', 'Queda 1 butaca'],
    [cupo(30, 150), 'pocas', 'Quedan 30 butacas'],
    [cupo(31, 150), 'hay', null],
    [cupo(150, 150), 'hay', null],
  ] as const)('%o → %s', (d, nivel, aviso) => {
    expect(nivelDeButacas(d)).toBe(nivel)
    expect(avisoDeButacas(d)).toBe(aviso)
  })

  it('una sala sin capacidad informada no se marca "pocas"', () => {
    expect(nivelDeButacas(cupo(5, 0))).toBe('hay')
  })
})

describe('ocupacion', () => {
  it('va de 0 a 1 y no se sale del rango', () => {
    expect(ocupacion(cupo(150, 150))).toBe(0)
    expect(ocupacion(cupo(0, 150))).toBe(1)
    expect(ocupacion(cupo(75, 150))).toBe(0.5)
    expect(ocupacion(cupo(200, 150))).toBe(0)
    expect(ocupacion(cupo(0, 0))).toBe(0)
  })
})

describe('faltaPara', () => {
  const ahora = new Date('2026-11-20T18:00:00Z')
  it.each([
    ['2026-11-20T18:25:00Z', 'Empieza en 25 min'],
    ['2026-11-20T19:10:00Z', 'Empieza en 1 h 10 min'],
    ['2026-11-20T20:59:00Z', 'Empieza en 2 h 59 min'],
    ['2026-11-20T21:00:00Z', null], // tres horas o más: no es "pronto"
    ['2026-11-20T18:00:00Z', null], // ya empezó
    ['2026-11-20T17:00:00Z', null],
  ])('%s → %s', (inicia, texto) => {
    expect(faltaPara(inicia, ahora)).toBe(texto)
  })
})

describe('proximas', () => {
  it('deja solo las que no empezaron, de la más cercana a la más lejana', () => {
    const f = (id: string, inicia_en: string) => ({ id, inicia_en }) as FuncionResumen
    const lista = [f('c', '2026-11-20T23:00:00Z'), f('a', '2026-11-20T17:00:00Z'), f('b', '2026-11-20T19:00:00Z')]
    expect(proximas(lista, new Date('2026-11-20T18:00:00Z')).map((x) => x.id)).toEqual(['b', 'c'])
  })
})
