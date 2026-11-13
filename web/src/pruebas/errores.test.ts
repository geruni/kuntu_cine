import { describe, expect, it } from 'vitest'

import { ErrorApi, SinConexion } from '../api/cliente'
import { erroresDeCampo, mensajeDeError, MENSAJE_SIN_CONEXION } from '../componentes/errores'

const error = (codigo: string, traza: string | null = 'traza-1', datos = {}) => new ErrorApi(409, codigo, traza, datos)

describe('mensajes de E12 §6', () => {
  it('ASIENTO_NO_DISPONIBLE nombra los asientos', () => {
    expect(mensajeDeError(error('ASIENTO_NO_DISPONIBLE'), { asientos: ['F-12', 'F-13'] })).toBe(
      'Alguien tomó los asientos F-12 y F-13 un instante antes. No se apartó ninguno. Elige otros.',
    )
    expect(mensajeDeError(error('ASIENTO_NO_DISPONIBLE'), { asientos: ['F-12'] })).toContain('el asiento F-12')
  })

  it('ASIENTO_AISLADO', () => {
    expect(mensajeDeError(error('ASIENTO_AISLADO'), { asientos: ['F-14'] })).toBe(
      'Tu selección deja un asiento solo (F-14). Mueve tu selección un lugar o incluye ese asiento.',
    )
  })

  it('PAGO_RECHAZADO reintentable y definitivo', () => {
    expect(
      mensajeDeError(error('PAGO_RECHAZADO'), {
        reintentable: true,
        motivoPago: 'fondos insuficientes',
        apartadoHasta: '2026-11-20T00:09:00Z',
        intentosRestantes: 2,
      }),
    ).toBe('Tu pago no pasó (fondos insuficientes). Tus asientos siguen apartados hasta las 7:09 p. m. Te quedan 2 intentos.')
    expect(mensajeDeError(error('PAGO_RECHAZADO'), { reintentable: false })).toBe(
      'No pudimos procesar tu pago y la compra se canceló. No se hizo ningún cobro. Tus asientos quedaron libres.',
    )
  })

  it('PASARELA_NO_DISPONIBLE con la hora del apartado y sin ella', () => {
    expect(mensajeDeError(error('PASARELA_NO_DISPONIBLE'), { apartadoHasta: '2026-11-20T00:09:00Z' })).toBe(
      'El sistema de pagos no responde. Tus asientos siguen apartados hasta las 7:09 p. m. Vuelve a intentar en unos segundos.',
    )
    expect(mensajeDeError(error('PASARELA_NO_DISPONIBLE'))).toBe(
      'El sistema de pagos no responde. Tus asientos siguen apartados unos minutos más. Vuelve a intentar en unos segundos.',
    )
  })

  it.each([
    ['APARTADO_VENCIDO', 'Se acabó el tiempo y tus asientos quedaron libres. No se hizo ningún cobro. Puedes volver a elegir.'],
    ['PASE_REQUERIDO', 'Tu turno para comprar venció. Vuelve a la fila para recibir uno nuevo.'],
    ['FILA_AGOTADA', 'Las entradas de esta preventa se agotaron. Gracias por esperar.'],
    ['LIMITE_DE_PETICIONES', 'Estás yendo muy rápido. Espera unos segundos e inténtalo de nuevo.'],
    ['FUERA_DE_PLAZO', 'Solo se puede cancelar hasta 2 horas antes de la función. Aún puedes revender tu entrada.'],
    ['CUENTA_BLOQUEADA', 'Demasiados intentos. Por seguridad, vuelve a intentar en 15 minutos.'],
  ])('%s', (codigo, texto) => {
    expect(mensajeDeError(error(codigo))).toBe(texto)
  })

  it('LIMITE_ASIENTOS con datos', () => {
    expect(mensajeDeError(error('LIMITE_ASIENTOS'), { maximo: 6, yaTiene: 4 })).toBe(
      'Puedes comprar hasta 6 entradas de esta película en preventa. Ya tienes 4.',
    )
  })

  it('ERROR_INTERNO muestra el código de traza', () => {
    expect(mensajeDeError(error('ERROR_INTERNO', 'abc123'))).toBe(
      'Algo falló de nuestro lado. No se hizo ningún cobro nuevo. Inténtalo otra vez; si persiste, indica el código abc123.',
    )
  })

  it('sin conexión, código desconocido y errores que no son de la API', () => {
    expect(mensajeDeError(new SinConexion())).toBe(MENSAJE_SIN_CONEXION)
    expect(mensajeDeError(error('CODIGO_QUE_NO_EXISTE'))).toMatch(/^No pudimos completar/)
    expect(mensajeDeError(new TypeError('x'))).toMatch(/^No pudimos completar/)
  })

  it('nunca muestra el detalle técnico', () => {
    const e = error('VALIDACION', null, { errores: [{ campo: 'nombre', mensaje: 'field required' }] })
    expect(mensajeDeError(e)).not.toContain('field required')
    expect(erroresDeCampo(e)).toEqual({ nombre: 'Revisa este dato.' })
    expect(erroresDeCampo(error('SIN_PERMISO'))).toEqual({})
  })
})
