import { describe, expect, it } from 'vitest'

import {
  normalizarBusqueda,
  ordenDeClave,
  posicionEnRango,
  presentar,
  separarReferencia,
  unidadDeClave,
  valorCrudo,
  valorLegible,
} from '../areas/gestion/parametros/catalogo'

describe('unidadDeClave', () => {
  it.each([
    ['apartado_duracion_seg', 'seg'],
    ['taquilla_venta_hasta_min', 'min'],
    ['ingreso_abre_min_antes', 'min'],
    ['cancelacion_plazo_eleccion_h', 'h'],
    ['cuenta_inactividad_dias', 'dias'],
    ['reclamo_plazo_dias_habiles', 'dias_habiles'],
    ['aforo_alerta_pct', 'pct'],
    ['yape_max_cargo_centimos', 'centimos'],
    ['max_asientos_por_compra', 'cantidad'],
    ['fila_ritmo_general_por_min', 'cantidad'],
    ['limite_cuenta_por_seg', 'cantidad'],
  ] as const)('%s → %s', (clave, unidad) => {
    expect(unidadDeClave(clave)).toBe(unidad)
  })
})

describe('valorLegible y valorCrudo', () => {
  it.each([
    [480, 'seg', undefined, '8 min', '480 s'],
    [150, 'seg', undefined, '2 min 30 s', '150 s'],
    [45, 'seg', undefined, '45 s', null],
    [120, 'min', undefined, '2 h', '120 min'],
    [20, 'min', undefined, '20 min', null],
    [48, 'h', undefined, '2 días', '48 h'],
    [5, 'h', undefined, '5 h', null],
    [1095, 'dias', undefined, '3 años', '1,095 días'],
    [15, 'dias_habiles', undefined, '15 días hábiles', null],
    [1, 'dias_habiles', undefined, '1 día hábil', null],
    [90, 'pct', undefined, '90 %', null],
    [70000, 'centimos', undefined, 'S/ 700.00', '70,000 céntimos'],
    [10, 'cantidad', 'butacas', '10 butacas', null],
    [1, 'cantidad', 'butacas', '1 butaca', null],
    [1, 'cantidad', 'por minuto', '1 por minuto', null],
  ] as const)('%d %s → %s', (valor, unidad, sufijo, legible, crudo) => {
    expect(valorLegible(valor, unidad, sufijo).replace(/[\u00a0\u202f]/g, ' ')).toBe(legible)
    expect(valorCrudo(valor, unidad)?.replace(/[\u00a0\u202f]/g, ' ') ?? null).toBe(crudo)
  })
})

describe('presentar', () => {
  it('usa la ficha del catálogo y separa la referencia de la descripción oficial', () => {
    const v = presentar({ clave: 'apartado_duracion_seg', descripcion: 'Duracion del apartado, en segundos (RN-12)' })
    expect(v).toMatchObject({ titulo: 'Tiempo para pagar lo apartado', grupo: 'Compra y apartado', unidad: 'seg', ref: 'RN-12' })
  })

  it('un parámetro desconocido se muestra con su descripción, en "Otros"', () => {
    const v = presentar({ clave: 'nuevo_umbral_pct', descripcion: 'Un umbral nuevo, en % (RN-99)' })
    expect(v).toMatchObject({ titulo: 'Un umbral nuevo, en %', grupo: 'Otros', unidad: 'pct', ref: 'RN-99', ayuda: '' })
    expect(ordenDeClave('nuevo_umbral_pct')).toBeGreaterThan(ordenDeClave('yape_max_cargo_centimos'))
  })

  it('separarReferencia sin paréntesis deja el texto entero', () => {
    expect(separarReferencia('Sin referencia')).toEqual({ texto: 'Sin referencia', ref: null })
  })
})

describe('posicionEnRango', () => {
  it('ubica el valor entre mínimo y máximo, y no inventa un tope', () => {
    expect(posicionEnRango(50, 0, 100)).toBe(0.5)
    expect(posicionEnRango(90, 1, 100)).toBeCloseTo(89 / 99)
    expect(posicionEnRango(200, 0, 100)).toBe(1)
    expect(posicionEnRango(5, 1, null)).toBeNull()
  })
})

it('normalizarBusqueda ignora tildes y mayúsculas', () => {
  expect(normalizarBusqueda('Duración del APARTADO')).toBe('duracion del apartado')
})
