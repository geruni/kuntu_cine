import { describe, expect, it } from 'vitest'

import {
  aCentimos, dia, diaDeFecha, diaYHora, duracion, fechaLima, hora, menorMonto, proximosDias, soles, solesDeCentimos,
} from '../componentes/formatos'

describe('soles (RNF-USA-05)', () => {
  it.each([
    ['18.50', 'S/ 18.50'],
    ['18.5', 'S/ 18.50'],
    ['18', 'S/ 18.00'],
    ['0.05', 'S/ 0.05'],
    ['1234.5', 'S/ 1,234.50'],
    ['1234567.89', 'S/ 1,234,567.89'],
    ['-3.20', '-S/ 3.20'],
  ])('%s → %s', (entrada, salida) => {
    expect(soles(entrada)).toBe(salida)
  })

  it('coincide con Intl.NumberFormat es-PE sin pasar el dinero por float', () => {
    const intl = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' })
    for (const texto of ['18.50', '22.00', '1234.50', '0.10']) {
      expect(soles(texto)).toBe(intl.format(Number(texto)).replace(/[\u00a0\u202f]/g, ' '))
    }
  })

  it('rechaza montos mal formados', () => {
    expect(() => soles('18,50')).toThrow()
    expect(() => soles('18.505')).toThrow()
    expect(() => soles('abc')).toThrow()
  })

  it('céntimos enteros', () => {
    expect(solesDeCentimos(1850)).toBe('S/ 18.50')
    expect(solesDeCentimos(5)).toBe('S/ 0.05')
    expect(solesDeCentimos(123456)).toBe('S/ 1,234.56')
    expect(() => solesDeCentimos(18.5)).toThrow()
  })

  it('compara montos en céntimos', () => {
    expect(aCentimos('18.5')).toBe(1850)
    expect(aCentimos('9')).toBe(900)
    expect(menorMonto(['22.00', null, '18.50', '35.00'])).toBe('18.50')
    expect(menorMonto([null, undefined])).toBeNull()
  })
})

describe('fechas en hora de Lima (E12 §1)', () => {
  // 19:30 en Lima = 00:30 UTC del día siguiente: el día y la hora no dependen de la zona del proceso.
  const funcion = '2026-11-20T00:30:00Z'

  it('formato "jue 19 nov · 7:30 p. m."', () => {
    expect(hora(funcion)).toBe('7:30 p. m.')
    expect(dia(funcion)).toBe('jue 19 nov')
    expect(diaYHora(funcion)).toBe('jue 19 nov · 7:30 p. m.')
    expect(hora('2026-11-19T16:00:00Z')).toBe('11:00 a. m.')
  })

  it('la fecha calendario es la de Lima', () => {
    expect(fechaLima(funcion)).toBe('2026-11-19')
    expect(fechaLima('2026-11-20T05:00:00Z')).toBe('2026-11-20')
    expect(diaDeFecha('2026-11-21')).toBe('sáb 21 nov')
  })

  it('próximos días sin saltos ni repeticiones', () => {
    const dias = proximosDias(new Date('2026-11-20T04:59:00Z'), 3)
    expect(dias).toEqual(['2026-11-19', '2026-11-20', '2026-11-21'])
  })

  it('duración', () => {
    expect(duracion(124)).toBe('2 h 4 min')
    expect(duracion(120)).toBe('2 h')
    expect(duracion(45)).toBe('45 min')
  })
})
